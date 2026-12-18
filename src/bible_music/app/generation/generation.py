"""Generate one free performance against the plan's bounded offline run."""

from hashlib import sha256

from bible_music.domain.production_run import (
    Evidence,
    Generation,
    RunLimits,
    Status,
)
from bible_music.domain.take import Take

from .commands import GenerateTakeCommand
from .errors import GenerationFailed, GenerationRejected
from .mapping.generation import generated_take, generation_offer
from .ports.outbound import (
    ApprovedArrangementReader,
    GenerationLedger,
    OfflineRunReader,
    PerformanceGenerator,
    TakeRegistration,
)
from .queries import GenerationOfferQuery
from .views import GeneratedTakeView, GenerationOfferView

_PERFORMANCES = 1
_MAXIMUM_CENTS = 0


class GenerateTake:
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

    def __call__(self, command: GenerateTakeCommand) -> GeneratedTakeView:
        limits = RunLimits(0, command.attempts_per_song, 0)
        approval = self._approvals.latest_arrangement(command.song)
        if approval is None or approval.revision != command.approval:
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
            Generation(command.song, _PERFORMANCES),
        )
        settled = Evidence(Status.SETTLED, charge_cents=0)
        try:
            wav = self._generator.generate(request)
        except GenerationRejected:
            self._ledger.record(
                run.run_id, command.operation_id, Evidence(Status.REJECTED)
            )
            raise
        except GenerationFailed:
            self._ledger.record(run.run_id, command.operation_id, settled)
            raise
        take = Take.create(approval.revision, sha256(wav).hexdigest())
        try:
            self._takes.register_generated_take(
                run.run_id, command.operation_id, take, wav
            )
        finally:
            self._ledger.record(run.run_id, command.operation_id, settled)
        return generated_take(take)


class GetGenerationOffer:
    def __init__(self, reader: OfflineRunReader) -> None:
        self._reader = reader

    def __call__(self, query: GenerationOfferQuery) -> GenerationOfferView:
        run = self._reader.offline_run(query.song.plan_revision)
        return generation_offer(run, query.song, _PERFORMANCES, _MAXIMUM_CENTS)
