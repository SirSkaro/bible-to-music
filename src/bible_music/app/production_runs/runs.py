"""Grant one reservation or reconcile one existing operation per command."""

from bible_music.domain.production_run import (
    Evidence,
    ProductionRun,
    RequestPrice,
    RunLimits,
    Status,
)
from bible_music.domain.usd import USD

from .commands import (
    ConfirmAcceptanceCommand,
    ConfirmRejectionCommand,
    ReportTimeoutCommand,
    ReserveArtistCommand,
    ReserveListeningCommand,
    ReserveRegionRepairCommand,
    SettleOperationCommand,
    StartProductionRunCommand,
)
from .mapping.run import to_run_view
from .ports.outbound import (
    ArtistReservations,
    EvidenceRecorder,
    ListeningReservations,
    RegionRepairReservations,
    RunReader,
    RunWriter,
)
from .queries import GetProductionRunQuery
from .views import ProductionRunView


class StartProductionRun:
    def __init__(self, writer: RunWriter) -> None:
        self._writer = writer

    def __call__(self, command: StartProductionRunCommand) -> ProductionRunView:
        limits = RunLimits(
            command.budget, command.attempts_per_song, command.repairs_per_take
        )
        run = ProductionRun.create(limits)
        self._writer.add(run)
        return to_run_view(run)


class GetProductionRun:
    def __init__(self, reader: RunReader) -> None:
        self._reader = reader

    def __call__(self, query: GetProductionRunQuery) -> ProductionRunView:
        return to_run_view(self._reader.get(query.run_id))


def _maximum(amount: USD | None) -> RequestPrice:
    if amount is None:
        raise ValueError("A capped run requires a known maximum charge.")
    return RequestPrice(amount)


class ReserveArtist:
    def __init__(self, reservations: ArtistReservations) -> None:
        self._reservations = reservations

    def __call__(self, command: ReserveArtistCommand) -> ProductionRunView:
        run = self._reservations.reserve_artist(
            command.run_id, command.operation_id, _maximum(command.maximum)
        )
        return to_run_view(run)


class ReserveListening:
    def __init__(self, reservations: ListeningReservations) -> None:
        self._reservations = reservations

    def __call__(self, command: ReserveListeningCommand) -> ProductionRunView:
        run = self._reservations.reserve_listening(
            command.run_id,
            command.operation_id,
            _maximum(command.maximum),
            command.audio,
        )
        return to_run_view(run)


class ReserveRegionRepair:
    def __init__(self, reservations: RegionRepairReservations) -> None:
        self._reservations = reservations

    def __call__(self, command: ReserveRegionRepairCommand) -> ProductionRunView:
        run = self._reservations.reserve_region_repair(
            command.run_id,
            command.operation_id,
            _maximum(command.maximum),
            command.parent,
        )
        return to_run_view(run)


class _Reconcile:
    def __init__(self, recorder: EvidenceRecorder) -> None:
        self._recorder = recorder

    def _record(
        self, run_id: str, operation_id: str, evidence: Evidence
    ) -> ProductionRunView:
        return to_run_view(self._recorder.record(run_id, operation_id, evidence))


class ReportTimeout(_Reconcile):
    def __call__(self, command: ReportTimeoutCommand) -> ProductionRunView:
        return self._record(
            command.run_id, command.operation_id, Evidence(Status.UNCERTAIN)
        )


class ConfirmRejection(_Reconcile):
    """The provider has confirmed zero work and no charge."""

    def __call__(self, command: ConfirmRejectionCommand) -> ProductionRunView:
        return self._record(
            command.run_id, command.operation_id, Evidence(Status.REJECTED)
        )


class ConfirmAcceptance(_Reconcile):
    def __call__(self, command: ConfirmAcceptanceCommand) -> ProductionRunView:
        return self._record(
            command.run_id,
            command.operation_id,
            Evidence(Status.ACCEPTED, command.job_id),
        )


class SettleOperation(_Reconcile):
    def __call__(self, command: SettleOperationCommand) -> ProductionRunView:
        evidence = Evidence(Status.SETTLED, charge=command.charge)
        return self._record(command.run_id, command.operation_id, evidence)
