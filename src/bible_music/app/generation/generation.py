"""Inspect and admit full performances against the plan’s bounded run."""

from collections.abc import Callable, Container, Mapping
from dataclasses import astuple, dataclass
from functools import cached_property
from hashlib import sha256
from json import dumps

from bible_music.app.settings.errors import PreferenceError
from bible_music.domain.arrangement import Arrangement, ArrangementRevision
from bible_music.domain.generation_progress import GenerationProgress, GenerationReport
from bible_music.domain.generation_request import (
    GeneratedPerformance,
    GenerationRequest,
    GeneratorIdentity,
)
from bible_music.domain.production_run import (
    Generation,
    GenerationQuote,
    ProductionRun,
    RequestPrice,
    RunLimits,
)
from bible_music.domain.scripture import SongPassage
from bible_music.domain.take import Take
from bible_music.domain.usd import USD, ZERO_USD

from .commands import GenerateTakesCommand, ResumeGenerationCommand
from .errors import (
    GenerationFailed,
    GenerationRejected,
    RecordingUnavailable,
    RecoveryFailed,
    RegistrationFailed,
)
from .mapping.generation import (
    generation_history,
    generation_offer,
    generation_progress,
    request_preview,
)
from .ports.outbound import (
    ApprovedArrangementReader,
    GenerationHistoryReader,
    GenerationLedger,
    GenerationRecords,
    GenerationRecovery,
    GenerationSnapshotReader,
    GeneratorPreference,
    PerformanceGenerator,
    PlanRunReader,
    QuotedSubmission,
    RecordingRetrieval,
    RequestPreparation,
    SubmissionRecords,
    TakeRegistration,
)
from .queries import (
    GenerationHistoryQuery,
    GenerationOfferQuery,
    InspectGenerationQuery,
)
from .views import (
    GenerationHistoryView,
    GenerationInspectionView,
    GenerationOfferView,
    GenerationProgressView,
    OfferKind,
    RequestPreviewView,
)


def _confirmation(quote: GenerationQuote, run_id: str | None) -> str:
    """Bind the inspected terms to the plan or the explicitly chosen run."""
    return sha256(dumps((astuple(quote), run_id)).encode()).hexdigest()


@dataclass(frozen=True)
class _Submission:
    quote: GenerationQuote
    recordings: RecordingRetrieval
    submit: Callable[
        [str, str, GenerationQuote],
        tuple[GenerationReport, tuple[GeneratedPerformance, ...]],
    ]
    check_price: Callable[[], GenerationQuote] | None = None


@dataclass(frozen=True)
class FreeGenerator:
    generator: PerformanceGenerator

    @cached_property
    def identity(self) -> GeneratorIdentity:
        return self.generator.identity()


@dataclass(frozen=True)
class PreviewedGenerator:
    """Without a submitter the producer can inspect the prepared request only."""

    preparation: RequestPreparation
    submitter: QuotedSubmission | None = None

    @cached_property
    def identity(self) -> GeneratorIdentity:
        identity = self.preparation.identity()
        if self.submitter is not None and self.submitter.identity() != identity:
            raise ValueError(f"Quoted submitter does not match {identity}.")
        return identity


GeneratorOption = FreeGenerator | PreviewedGenerator


class GeneratorSelection:
    """Resolve the workspace choice afresh for each offer and submission."""

    def __init__(
        self,
        preference: GeneratorPreference,
        generators: tuple[GeneratorOption, ...],
        *,
        max_ledger_amount: USD,
    ) -> None:
        self._max_ledger_amount = max_ledger_amount
        self._preference = preference
        self._revised: GenerationQuote | None = None
        self._generators: dict[GeneratorIdentity, GeneratorOption] = {}
        for generator in generators:
            identity = generator.identity
            if identity in self._generators:
                raise ValueError(f"Duplicate generator identity {identity}.")
            self._generators[identity] = generator

    def current(self) -> GeneratorIdentity:
        return self._preference.current()

    def previewed(self, identity: GeneratorIdentity) -> PreviewedGenerator | None:
        option = self._generators.get(identity)
        return option if isinstance(option, PreviewedGenerator) else None

    def free_generator(self, identity: GeneratorIdentity) -> PerformanceGenerator:
        option = self._generators.get(identity)
        if isinstance(option, FreeGenerator):
            return option.generator
        label = self._preference.label(identity)
        raise GenerationRejected(
            f"{label} generation is unavailable. Choose another generator in Settings."
        )

    def _recordable_price(self, price: RequestPrice | None) -> RequestPrice | None:
        if price is not None and price.amount > self._max_ledger_amount:
            return None
        return price

    def quote(
        self, option: PreviewedGenerator, request: GenerationRequest, work: Generation
    ) -> tuple[QuotedSubmission, GenerationQuote]:
        provider = option.submitter
        if provider is not None:
            request.require_generator(provider.identity())
            revised = self._revised
            if revised and revised.request == request and revised.work == work:
                return provider, revised
            price = self._recordable_price(
                provider.preview_price(request, work.choices)
            )
            if price is not None:
                return provider, GenerationQuote(request, work, price)
        label = self._preference.label(request.generator)
        raise GenerationRejected(
            f"{label} generation is unavailable. No price for this request."
        )

    def submission(self, song: SongPassage, approval: Arrangement) -> _Submission:
        identity = self.current()
        option = self.previewed(identity)
        if option is None:
            generator = self.free_generator(identity)
            request, work = _prepare(generator, identity, approval, song)
            return _Submission(
                GenerationQuote(request, work, RequestPrice(ZERO_USD)),
                generator,
                lambda run, operation, admitted: generator.submit(
                    run, operation, admitted.request
                ),
            )
        request, work = _prepare(option.preparation, identity, approval, song)
        provider, quote = self.quote(option, request, work)
        return _Submission(
            quote,
            provider,
            provider.submit_quoted,
            lambda: self._check_price(provider, quote),
        )

    def _check_price(
        self, provider: QuotedSubmission, quote: GenerationQuote
    ) -> GenerationQuote:
        checked = self._recordable_price(
            provider.check_price(quote.request, quote.work.choices)
        )
        if checked is None:
            raise GenerationRejected("Price check unavailable. Nothing submitted.")
        return GenerationQuote(quote.request, quote.work, checked)

    def require_exact_price(
        self, offered: GenerationQuote, checked: GenerationQuote
    ) -> None:
        if checked != offered:
            self._revised = checked
            raise GenerationRejected("Price changed. Inspect the new offer.")


class GenerateTakes:
    def __init__(
        self,
        approvals: ApprovedArrangementReader,
        ledger: GenerationLedger,
        selection: GeneratorSelection,
        takes: TakeRegistration,
    ) -> None:
        self._approvals = approvals
        self._ledger = ledger
        self._selection = selection
        self._takes = takes

    def __call__(self, command: GenerateTakesCommand) -> GenerationProgressView:
        limits = RunLimits(command.budget, command.attempts_per_song, 0)
        approval = _approved(self._approvals, command.song, command.approval)
        submission = self._selection.submission(command.song, approval)
        if submission.check_price is not None:
            if _confirmation(submission.quote, command.run_id) != command.confirmation:
                raise GenerationRejected(
                    "Request, run or price changed. Inspect the new offer."
                )
            current = self._ledger.run_for_plan(
                plan=command.song.plan_revision, run_id=command.run_id
            )
            capacity = current if current is not None else limits
            capacity.require_capacity(submission.quote)
            self._selection.require_exact_price(
                submission.quote, submission.check_price()
            )
        elif command.confirmation is not None:
            raise GenerationRejected("Generator changed. Inspect the new offer.")
        run = self._ledger.admit(
            submission.quote,
            limits,
            operation_id=command.operation_id,
            run_id=command.run_id,
            automatic_review=command.automatic_review,
        )
        return _perform(
            run,
            command.operation_id,
            submission,
            self._ledger,
            self._takes,
        )


def _perform(
    run: ProductionRun,
    operation_id: str,
    submission: _Submission,
    ledger: SubmissionRecords,
    takes: TakeRegistration,
) -> GenerationProgressView:
    quote = submission.quote
    key = run.run_id, operation_id
    try:
        report, delivered = submission.submit(*key, quote)
    except GenerationRejected:
        ledger.reject_unsubmitted(*key, quote)
        raise
    except GenerationFailed as error:
        ledger.record_progress(*key, GenerationReport(error.evidence, ()))
        raise
    progress = ledger.record_progress(*key, report)
    return _retrieve(progress, ledger, submission.recordings, takes, [], delivered)


def _approved(
    reader: ApprovedArrangementReader, song: SongPassage, revision: ArrangementRevision
) -> Arrangement:
    approval = reader.latest_arrangement(song)
    if approval is None:
        raise ValueError("The latest approved arrangement is no longer available.")
    if approval.revision != revision:
        raise ValueError("Reopen the latest approved arrangement before generating.")
    return approval


def _prepare(
    preparer: RequestPreparation,
    identity: GeneratorIdentity,
    approval: Arrangement,
    song: SongPassage,
) -> tuple[GenerationRequest, Generation]:
    request = preparer.prepare(approval)
    request.require_generator(identity)
    request.require_approval(approval)
    return request, Generation(song, preparer.performance_count())


class GetGenerationHistory:
    def __init__(
        self, reader: GenerationHistoryReader, recovery: Container[GeneratorIdentity]
    ) -> None:
        self._reader = reader
        self._recovery = recovery

    def __call__(self, query: GenerationHistoryQuery) -> GenerationHistoryView:
        return _history(self._reader.generations(query.song), self._recovery)


def _history(
    operations: tuple[GenerationProgress, ...], recovery: Container[GeneratorIdentity]
) -> GenerationHistoryView:
    return generation_history(
        tuple(
            (item, item.outstanding and item.request.generator in recovery)
            for item in operations
        )
    )


@dataclass(frozen=True)
class _Proposal:
    """Prepared locally before inspecting the current run."""

    kind: OfferKind
    performances: int
    preview: RequestPreviewView | None = None
    quote: GenerationQuote | None = None
    refusal: str | None = None

    def assess(
        self, run: ProductionRun | None, song: SongPassage, run_id: str | None
    ) -> GenerationOfferView:
        refusal = self.refusal
        confirmation = None
        if self.quote is not None:
            try:
                if run is not None:
                    run.require_capacity(self.quote)
                if self.kind is OfferKind.QUOTED:
                    confirmation = _confirmation(self.quote, run_id)
            except ValueError as error:
                refusal = str(error)
        return generation_offer(
            run,
            song,
            self.performances,
            self.quote.price if self.quote else None,
            self.kind,
            refusal,
            self.preview,
            confirmation,
        )


def _propose(
    selection: GeneratorSelection,
    approvals: ApprovedArrangementReader,
    song: SongPassage,
    revision: ArrangementRevision,
) -> _Proposal:
    try:
        identity = selection.current()
        approval = _approved(approvals, song, revision)
        option = selection.previewed(identity)
        if option is None:
            generator = selection.free_generator(identity)
            request, work = _prepare(generator, identity, approval, song)
            quote = GenerationQuote(request, work, RequestPrice(ZERO_USD))
            return _Proposal(OfferKind.FREE, work.choices, quote=quote)
        request, work = _prepare(option.preparation, identity, approval, song)
        preview = request_preview(request)
        try:
            _, quote = selection.quote(option, request, work)
        except (GenerationRejected, ValueError) as error:
            return _Proposal(
                OfferKind.INSPECTION_ONLY, work.choices, preview, refusal=str(error)
            )
        return _Proposal(OfferKind.QUOTED, work.choices, preview, quote)
    except (GenerationRejected, PreferenceError, ValueError) as error:
        return _Proposal(OfferKind.UNAVAILABLE, 0, refusal=str(error))


class GetGenerationOffer:
    def __init__(
        self,
        reader: PlanRunReader,
        selection: GeneratorSelection,
        approvals: ApprovedArrangementReader,
    ) -> None:
        self._selection = selection
        self._reader = reader
        self._approvals = approvals

    def __call__(self, query: GenerationOfferQuery) -> GenerationOfferView:
        proposal = _propose(
            self._selection, self._approvals, query.song, query.approval
        )
        run = self._reader.run_for_plan(
            plan=query.song.plan_revision, run_id=query.run_id
        )
        return proposal.assess(run, query.song, query.run_id)


class InspectGeneration:
    """Show an offer alongside history drawn from the same local snapshot."""

    def __init__(
        self,
        reader: GenerationSnapshotReader,
        selection: GeneratorSelection,
        approvals: ApprovedArrangementReader,
        recovery: Container[GeneratorIdentity],
    ) -> None:
        self._reader = reader
        self._selection = selection
        self._approvals = approvals
        self._recovery = recovery

    def __call__(self, query: InspectGenerationQuery) -> GenerationInspectionView:
        proposal = _propose(
            self._selection, self._approvals, query.song, query.approval
        )
        run, operations = self._reader.generation_snapshot(query.song)
        return GenerationInspectionView(
            proposal.assess(run, query.song, None), _history(operations, self._recovery)
        )


class ResumeGeneration:
    def __init__(
        self,
        records: GenerationRecords,
        recovery: Mapping[GeneratorIdentity, Callable[[], GenerationRecovery]],
        takes: TakeRegistration,
    ) -> None:
        self._records = records
        self._recovery = recovery
        self._takes = takes

    def __call__(self, command: ResumeGenerationCommand) -> GenerationProgressView:
        progress = self._records.progress(command.run_id, command.operation_id)
        return self.resume(progress)

    def resume(self, progress: GenerationProgress) -> GenerationProgressView:
        if not progress.outstanding:
            return generation_progress(progress)
        open_recovery = self._recovery.get(progress.request.generator)
        if open_recovery is None:
            return generation_progress(
                progress, ("Restore the original generator to resume.",)
            )
        generator = open_recovery()
        try:
            progress.request.require_generator(generator.identity())
        except ValueError as error:
            return generation_progress(progress, (str(error),))
        failures: list[str] = []
        if progress.needs_report:
            try:
                report = generator.reconcile(progress)
                progress = self._records.record_progress(
                    progress.run_id, progress.operation.reservation.operation_id, report
                )
            except RecoveryFailed as error:
                failures.append(str(error))
        return _retrieve(progress, self._records, generator, self._takes, failures)


def _retrieve(
    progress: GenerationProgress,
    records: GenerationRecords,
    generator: RecordingRetrieval,
    takes: TakeRegistration,
    failures: list[str],
    delivered: tuple[GeneratedPerformance, ...] = (),
) -> GenerationProgressView:
    run_id = progress.run_id
    operation_id = progress.operation.reservation.operation_id
    inline = {item.result_id: item.wav for item in delivered}
    for result_id in progress.pending:
        try:
            audio = inline.get(result_id) or generator.retrieve(progress, result_id)
            performance = GeneratedPerformance(result_id, audio)
            take = Take.create(progress.request.approval, sha256(audio).hexdigest())
            takes.register_generated_take(run_id, operation_id, take, performance)
        except RecordingUnavailable as error:
            records.mark_unavailable(run_id, operation_id, result_id, str(error))
        except RegistrationFailed as error:
            records.pause_automatic_checks(run_id, operation_id)
            failures.append(str(error))
        except RecoveryFailed as error:
            failures.append(str(error))
    if progress.pending:
        progress = records.progress(run_id, operation_id)
    return generation_progress(progress, tuple(failures))
