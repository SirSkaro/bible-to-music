"""Generate free performances against the plan's bounded offline run."""

from hashlib import sha256

from bible_music.domain.generation_request import GeneratedPerformance
from bible_music.domain.production_run import (
    Evidence,
    Generation,
    RunLimits,
    Status,
)
from bible_music.domain.take import Take

from .commands import GenerateTakesCommand
from .errors import GenerationFailed, GenerationRejected, RegistrationFailed
from .mapping.generation import generation_offer
from .ports.outbound import (
    ApprovedArrangementReader,
    GenerationLedger,
    OfflineRunReader,
    PerformanceGenerator,
    TakeRegistration,
)
from .queries import GenerationOfferQuery
from .views import GeneratedTakesView, GenerationOfferView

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

    def __call__(self, command: GenerateTakesCommand) -> GeneratedTakesView:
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
            Generation(command.song, self._generator.performance_count()),
        )
        settled = Evidence(Status.SETTLED, charge_cents=0)
        try:
            performances = self._generator.generate(request)
        except GenerationRejected:
            self._ledger.record(
                run.run_id, command.operation_id, Evidence(Status.REJECTED)
            )
            raise
        except GenerationFailed:
            self._ledger.record(run.run_id, command.operation_id, settled)
            raise
        try:
            return self._register(command, run.run_id, performances)
        finally:
            self._ledger.record(run.run_id, command.operation_id, settled)

    def _register(
        self,
        command: GenerateTakesCommand,
        run_id: str,
        performances: tuple[GeneratedPerformance, ...],
    ) -> GeneratedTakesView:
        registered: dict[str, str] = {}
        failures: list[str] = []
        for performance in performances:
            if performance.result_id in registered:
                continue
            take = Take.create(command.approval, sha256(performance.wav).hexdigest())
            try:
                registered[performance.result_id] = self._takes.register_generated_take(
                    run_id, command.operation_id, take, performance
                )
            except RegistrationFailed as error:
                failures.append(str(error))
        return GeneratedTakesView(tuple(registered.values()), tuple(failures))


class GetGenerationOffer:
    def __init__(
        self, reader: OfflineRunReader, generator: PerformanceGenerator
    ) -> None:
        self._generator = generator
        self._reader = reader

    def __call__(self, query: GenerationOfferQuery) -> GenerationOfferView:
        run = self._reader.offline_run(query.song.plan_revision)
        return generation_offer(
            run, query.song, self._generator.performance_count(), _MAXIMUM_CENTS
        )
