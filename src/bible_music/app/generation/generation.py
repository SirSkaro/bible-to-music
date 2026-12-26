"""Inspect and admit full performances against the plan’s bounded run."""

from collections.abc import Callable, Mapping
from dataclasses import astuple, dataclass
from hashlib import sha256
from json import dumps

from bible_music.domain.arrangement import Arrangement, ArrangementRevision
from bible_music.domain.generation_progress import GenerationProgress, GenerationReport
from bible_music.domain.generation_request import (
    GeneratedPerformance,
    GenerationRequest,
    GeneratorIdentity,
)
from bible_music.domain.production_run import (
    Evidence,
    Generation,
    GenerationQuote,
    RequestPrice,
    RunLimits,
    Status,
)
from bible_music.domain.scripture import SongPassage
from bible_music.domain.take import Take
from bible_music.domain.usd import ZERO_USD

from .commands import GenerateTakesCommand, ResumeGenerationCommand
from .errors import (
    GenerationFailed,
    GenerationRejected,
    RecordingUnavailable,
    RecoveryFailed,
    RegistrationFailed,
)
from .mapping.generation import generation_offer, generation_progress, request_preview
from .ports.outbound import (
    ApprovedArrangementReader,
    GenerationLedger,
    GenerationRecords,
    GenerationRecovery,
    GeneratorPreference,
    PerformanceGenerator,
    PlanRunReader,
    QuotedSubmission,
    RecordingRetrieval,
    RequestPreparation,
    TakeRegistration,
)
from .queries import GenerationOfferQuery
from .views import GenerationOfferView, GenerationProgressView


def _confirmation(quote: GenerationQuote, run_id: str | None) -> str:
    """Bind the inspected terms to the plan or the explicitly chosen run."""
    return sha256(dumps((astuple(quote), run_id)).encode()).hexdigest()


@dataclass(frozen=True)
class _Submission:
    quote: GenerationQuote
    recordings: RecordingRetrieval
    submit: Callable[
        [str, str], tuple[GenerationReport, tuple[GeneratedPerformance, ...]]
    ]


class GeneratorSelection:
    """Resolve the workspace choice afresh for each offer and submission."""

    def __init__(
        self,
        preference: GeneratorPreference,
        free: tuple[PerformanceGenerator, ...],
        preparations: tuple[RequestPreparation, ...] = (),
        quoted: tuple[QuotedSubmission, ...] = (),
    ) -> None:
        self._preference = preference
        self._free = {generator.identity(): generator for generator in free}
        self._preparations = {item.identity(): item for item in preparations}
        self._revised: GenerationQuote | None = None
        self._quoted = {item.identity(): item for item in quoted}
        if self._free.keys() & (self._preparations.keys() | self._quoted.keys()):
            raise ValueError("A previewed or quoted generator cannot also be free.")

    def preparation(self, identity: GeneratorIdentity) -> RequestPreparation | None:
        return self._preparations.get(identity)

    def quote(
        self, request: GenerationRequest, work: Generation
    ) -> tuple[QuotedSubmission, GenerationQuote]:
        provider = self._quoted.get(request.generator)
        if provider is not None:
            request.require_generator(provider.identity())
            revised = self._revised
            if revised and revised.request == request and revised.work == work:
                return provider, revised
            price = provider.preview_price(request, work.choices)
            if price is not None:
                return provider, GenerationQuote(request, work, price)
        label = self.label(request.generator)
        raise GenerationRejected(
            f"{label} generation is unavailable. No price for this request."
        )

    def submission(
        self, command: GenerateTakesCommand, approval: Arrangement
    ) -> _Submission:
        identity = self.current()
        if command.confirmation is None:
            generator = self.free_generator(identity)
            request = _prepare(generator, identity, approval)
            work = Generation(command.song, generator.performance_count())
            return _Submission(
                GenerationQuote(request, work, RequestPrice(ZERO_USD)),
                generator,
                lambda run, operation: generator.submit(run, operation, request),
            )
        preparer = self.preparation(identity)
        if preparer is None:
            raise GenerationRejected("Generator changed. Inspect the new offer.")
        request = _prepare(preparer, identity, approval)
        work = Generation(command.song, preparer.performance_count())
        provider, quote = self.quote(request, work)
        if _confirmation(quote, command.run_id) != command.confirmation:
            raise GenerationRejected(
                "Request, run or price changed. Inspect the new offer."
            )
        checked = provider.check_price(request, work.choices)
        if checked is None:
            raise GenerationRejected("Price check unavailable. Nothing submitted.")
        if checked != quote.price:
            self._revised = GenerationQuote(request, work, checked)
            raise GenerationRejected("Price changed. Inspect the new offer.")
        return _Submission(
            quote,
            provider,
            lambda run, operation: provider.submit_quoted(run, operation, quote),
        )

    def current(self) -> GeneratorIdentity:
        return self._preference.current()

    def label(self, identity: GeneratorIdentity) -> str:
        return self._preference.label(identity)

    def free_generator(self, identity: GeneratorIdentity) -> PerformanceGenerator:
        generator = self._free.get(identity)
        if generator is None:
            label = self._preference.label(identity)
            raise GenerationRejected(
                f"{label} generation is unavailable. Choose another generator in Settings."
            )
        return generator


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
        submission = self._selection.submission(command, approval)
        run = self._ledger.admit(
            submission.quote,
            limits,
            operation_id=command.operation_id,
            run_id=command.run_id,
        )
        key = run.run_id, command.operation_id
        try:
            report, delivered = submission.submit(*key)
        except GenerationRejected:
            self._ledger.record_progress(
                *key, GenerationReport(Evidence(Status.REJECTED))
            )
            raise
        except GenerationFailed as error:
            self._ledger.record_progress(*key, GenerationReport(error.evidence, ()))
            raise
        progress = self._ledger.record_progress(*key, report)
        return _retrieve(
            progress, self._ledger, submission.recordings, self._takes, [], delivered
        )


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
    preparer: RequestPreparation, identity: GeneratorIdentity, approval: Arrangement
) -> GenerationRequest:
    request = preparer.prepare(approval)
    request.require_generator(identity)
    request.require_approval(approval)
    return request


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
        run = self._reader.run_for_plan(
            plan=query.song.plan_revision, run_id=query.run_id
        )
        identity = self._selection.current()
        preparer = self._selection.preparation(identity)
        confirmation = None
        price = None
        preview = None
        count = 0
        unavailable = ""
        try:
            if preparer is None:
                count = self._selection.free_generator(identity).performance_count()
                price = RequestPrice(ZERO_USD)
            else:
                approval = _approved(self._approvals, query.song, query.approval)
                request = _prepare(preparer, identity, approval)
                work = Generation(query.song, preparer.performance_count())
                preview = request_preview(request, work.choices)
                _, quote = self._selection.quote(request, work)
                price = quote.price
                if run is not None:
                    run.require_capacity(quote)
                confirmation = _confirmation(quote, query.run_id)
                count = work.choices
        except (GenerationRejected, ValueError) as error:
            unavailable = str(error)
        return generation_offer(
            run,
            query.song,
            count,
            price,
            self._reader.generations(query.song),
            unavailable,
            preview,
            confirmation,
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
                    command.run_id, command.operation_id, report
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
        except (RecoveryFailed, RegistrationFailed) as error:
            failures.append(str(error))
    if progress.pending:
        progress = records.progress(run_id, operation_id)
    return generation_progress(progress, tuple(failures))
