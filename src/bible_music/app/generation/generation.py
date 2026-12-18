"""Generate free performances against the plan's bounded offline run."""

from hashlib import sha256

from bible_music.domain.generation_progress import GenerationProgress, GenerationReport
from bible_music.domain.generation_request import GeneratedPerformance
from bible_music.domain.production_run import (
    Evidence,
    Generation,
    RunLimits,
    Status,
)
from bible_music.domain.take import Take

from .commands import GenerateTakesCommand, ResumeGenerationCommand
from .errors import (
    GenerationFailed,
    GenerationRejected,
    RecordingUnavailable,
    RecoveryFailed,
    RegistrationFailed,
)
from .mapping.generation import generation_offer, generation_progress
from .ports.outbound import (
    ApprovedArrangementReader,
    GenerationLedger,
    GenerationRecords,
    GenerationRecovery,
    OfflineRunReader,
    PerformanceGenerator,
    RecordingRetrieval,
    TakeRegistration,
)
from .queries import GenerationOfferQuery
from .views import GenerationOfferView, GenerationProgressView

_MAXIMUM_CENTS = 0


class GenerateTakes:
    def __init__(
        self,
        approvals: ApprovedArrangementReader,
        ledger: GenerationLedger,
        generator: PerformanceGenerator,
        takes: TakeRegistration,
    ) -> None:
        self._approvals = approvals
        self._ledger = ledger
        self._generator = generator
        self._takes = takes

    def __call__(self, command: GenerateTakesCommand) -> GenerationProgressView:
        limits = RunLimits(0, command.attempts_per_song, 0)
        approval = self._approvals.latest_arrangement(command.song)
        if approval is None:
            raise ValueError("The latest approved arrangement is no longer available.")
        if approval.revision != command.approval:
            raise ValueError(
                "Reopen the latest approved arrangement before generating."
            )
        request = self._generator.prepare(approval)
        request.require_approval(approval)
        run = self._ledger.admit(
            request,
            limits,
            command.operation_id,
            _MAXIMUM_CENTS,
            Generation(command.song, self._generator.performance_count()),
        )
        key = run.run_id, command.operation_id
        try:
            report, delivered = self._generator.submit(*key, request)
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
            progress, self._ledger, self._generator, self._takes, [], delivered
        )


class GetGenerationOffer:
    def __init__(
        self, reader: OfflineRunReader, generator: PerformanceGenerator
    ) -> None:
        self._generator = generator
        self._reader = reader

    def __call__(self, query: GenerationOfferQuery) -> GenerationOfferView:
        run = self._reader.offline_run(query.song.plan_revision)
        return generation_offer(
            run,
            query.song,
            self._generator.performance_count(),
            _MAXIMUM_CENTS,
            self._reader.generations(query.song),
        )


class ResumeGeneration:
    def __init__(
        self,
        records: GenerationRecords,
        generator: GenerationRecovery,
        takes: TakeRegistration,
    ) -> None:
        self._records = records
        self._generator = generator
        self._takes = takes

    def __call__(self, command: ResumeGenerationCommand) -> GenerationProgressView:
        progress = self._records.progress(command.run_id, command.operation_id)
        failures: list[str] = []
        if progress.needs_report:
            try:
                report = self._generator.reconcile(progress)
                progress = self._records.record_progress(
                    command.run_id, command.operation_id, report
                )
            except RecoveryFailed as error:
                failures.append(str(error))
        return _retrieve(
            progress, self._records, self._generator, self._takes, failures
        )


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
