from typing import Protocol

from ..commands import (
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
from ..queries import GetProductionRunQuery
from ..views import ProductionRunView


class StartProductionRunPort(Protocol):
    def __call__(self, command: StartProductionRunCommand) -> ProductionRunView: ...


class GetProductionRunPort(Protocol):
    def __call__(self, query: GetProductionRunQuery) -> ProductionRunView: ...


class ReserveGenerationPort(Protocol):
    def __call__(self, command: ReserveGenerationCommand) -> ProductionRunView: ...


class ConfirmAcceptancePort(Protocol):
    def __call__(self, command: ConfirmAcceptanceCommand) -> ProductionRunView: ...


class SettleOperationPort(Protocol):
    def __call__(self, command: SettleOperationCommand) -> ProductionRunView: ...


class ReportTimeoutPort(Protocol):
    def __call__(self, command: ReportTimeoutCommand) -> ProductionRunView: ...


class ConfirmRejectionPort(Protocol):
    def __call__(self, command: ConfirmRejectionCommand) -> ProductionRunView: ...


class ReserveArtistPort(Protocol):
    def __call__(self, command: ReserveArtistCommand) -> ProductionRunView: ...


class ReserveListeningPort(Protocol):
    def __call__(self, command: ReserveListeningCommand) -> ProductionRunView: ...


class ReserveRegionRepairPort(Protocol):
    def __call__(self, command: ReserveRegionRepairCommand) -> ProductionRunView: ...
