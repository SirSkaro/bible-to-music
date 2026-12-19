"""Generate free performances against the plan's bounded offline run."""

from collections.abc import Mapping
from hashlib import sha256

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
    RunLimits,
    Status,
)
from bible_music.domain.scripture import SongPassage
from bible_music.domain.take import Take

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
    OfflineRunReader,
    PerformanceGenerator,
    RecordingRetrieval,
    RequestPreparation,
    TakeRegistration,
)
from .queries import GenerationOfferQuery
from .views import GenerationOfferView, GenerationProgressView

_MAXIMUM_CENTS = 0


class GeneratorSelection:
    """Resolve the workspace choice afresh for each offer and submission."""

    def __init__(
        self,
        preference: GeneratorPreference,
        installed: tuple[PerformanceGenerator, ...],
    ) -> None:
        self._preference = preference
        self._installed = {generator.identity(): generator for generator in installed}

    def current(self) -> GeneratorIdentity:
        return self._preference.current()

    def label(self, identity: GeneratorIdentity) -> str:
        return self._preference.label(identity)

    def for_submission(self, identity: GeneratorIdentity) -> PerformanceGenerator:
        generator = self._installed.get(identity)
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
        limits = RunLimits(0, command.attempts_per_song, 0)
        approval = _approved(self._approvals, command.song, command.approval)
        identity = self._selection.current()
        generator = self._selection.for_submission(identity)
        request = _prepare(generator, identity, approval)
        run = self._ledger.admit(
            request,
            limits,
            command.operation_id,
            _MAXIMUM_CENTS,
            Generation(command.song, generator.performance_count()),
        )
        key = run.run_id, command.operation_id
        try:
            report, delivered = generator.submit(*key, request)
        except GenerationRejected:
            self._ledger.record_progress(
                *key, GenerationReport(Evidence(Status.REJECTED))
            )
            raise
        except GenerationFailed as error:
            self._ledger.record_progress(*key, GenerationReport(error.evidence, ()))
            raise
        progress = self._ledger.record_progress(*key, report)
        return _retrieve(progress, self._ledger, generator, self._takes, [], delivered)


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
        reader: OfflineRunReader,
        selection: GeneratorSelection,
        approvals: ApprovedArrangementReader,
        preview_only: tuple[RequestPreparation, ...] = (),
    ) -> None:
        self._selection = selection
        self._reader = reader
        self._approvals = approvals
        self._preview_only = {item.identity(): item for item in preview_only}

    def __call__(self, query: GenerationOfferQuery) -> GenerationOfferView:
        run = self._reader.offline_run(query.song.plan_revision)
        identity = self._selection.current()
        preparer = self._preview_only.get(identity)
        preview = None
        count = 0
        unavailable = ""
        try:
            if preparer is None:
                count = self._selection.for_submission(identity).performance_count()
            else:
                approval = _approved(self._approvals, query.song, query.approval)
                request = _prepare(preparer, identity, approval)
                preview = request_preview(request, preparer.performance_count())
                label = self._selection.label(identity)
                unavailable = (
                    f"{label} generation is unavailable. Offline preview only."
                )
        except (GenerationRejected, ValueError) as error:
            unavailable = str(error)
        return generation_offer(
            run,
            query.song,
            count,
            _MAXIMUM_CENTS,
            self._reader.generations(query.song),
            unavailable,
            preview,
        )


class ResumeGeneration:
    def __init__(
        self,
        records: GenerationRecords,
        recovery: Mapping[GeneratorIdentity, GenerationRecovery],
        takes: TakeRegistration,
    ) -> None:
        self._records = records
        self._recovery = recovery
        self._takes = takes

    def __call__(self, command: ResumeGenerationCommand) -> GenerationProgressView:
        progress = self._records.progress(command.run_id, command.operation_id)
        generator = self._recovery.get(progress.request.generator)
        if generator is None:
            return generation_progress(
                progress, ("Restore the original generator to resume.",)
            )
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
