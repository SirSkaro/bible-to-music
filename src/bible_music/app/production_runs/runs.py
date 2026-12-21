"""Grant one reservation or reconcile one existing operation per command."""

from bible_music.domain.production_run import (
    ArtistRequest,
    BillableWork,
    Evidence,
    Generation,
    Listening,
    ProductionRun,
    RegionRepair,
    RequestPrice,
    Reservation,
    RunLimits,
    Status,
)

from .commands import (
    ConfirmAcceptanceCommand,
    ConfirmRejectionCommand,
    ReportTimeoutCommand,
    ReserveArtistCommand,
    ReserveGenerationCommand,
    ReserveListeningCommand,
    ReserveRegionRepairCommand,
    SettleOperationCommand,
    StartProductionRunCommand,
)
from .mapping.run import to_run_view
from .ports.outbound import EvidenceRecorder, Reservations, RunReader, RunWriter
from .queries import GetProductionRunQuery
from .views import ProductionRunView


class StartProductionRun:
    def __init__(self, writer: RunWriter) -> None:
        self._writer = writer

    def __call__(self, command: StartProductionRunCommand) -> ProductionRunView:
        limits = RunLimits(
            command.budget_mills, command.attempts_per_song, command.repairs_per_take
        )
        run = ProductionRun.create(limits)
        self._writer.add(run)
        return to_run_view(run)


class GetProductionRun:
    def __init__(self, reader: RunReader) -> None:
        self._reader = reader

    def __call__(self, query: GetProductionRunQuery) -> ProductionRunView:
        return to_run_view(self._reader.get(query.run_id))


class _Reserve:
    def __init__(self, reservations: Reservations) -> None:
        self._reservations = reservations

    def _reserve(
        self, run_id: str, operation_id: str, maximum: int | None, work: BillableWork
    ) -> ProductionRunView:
        if maximum is None:
            raise ValueError("A capped run requires a known maximum charge.")
        request = Reservation(operation_id, RequestPrice(maximum), work)
        return to_run_view(self._reservations.reserve(run_id, request))


class ReserveGeneration(_Reserve):
    def __call__(self, command: ReserveGenerationCommand) -> ProductionRunView:
        work = Generation(command.song, command.choices)
        return self._reserve(
            command.run_id, command.operation_id, command.maximum_mills, work
        )


class ReserveArtist(_Reserve):
    def __call__(self, command: ReserveArtistCommand) -> ProductionRunView:
        return self._reserve(
            command.run_id, command.operation_id, command.maximum_mills, ArtistRequest()
        )


class ReserveListening(_Reserve):
    def __call__(self, command: ReserveListeningCommand) -> ProductionRunView:
        return self._reserve(
            command.run_id,
            command.operation_id,
            command.maximum_mills,
            Listening(command.audio),
        )


class ReserveRegionRepair(_Reserve):
    def __call__(self, command: ReserveRegionRepairCommand) -> ProductionRunView:
        return self._reserve(
            command.run_id,
            command.operation_id,
            command.maximum_mills,
            RegionRepair(command.parent),
        )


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
        evidence = Evidence(Status.SETTLED, charge_mills=command.charge_mills)
        return self._record(command.run_id, command.operation_id, evidence)
