from typing import Protocol

from ..commands import SaveProductionObjectiveCommand
from ..queries import InspectProductionObjectiveQuery
from ..views import ObjectiveInspectionView, ProductionObjectiveView


class SaveProductionObjectivePort(Protocol):
    def __call__(
        self, command: SaveProductionObjectiveCommand
    ) -> ProductionObjectiveView: ...


class InspectProductionObjectivePort(Protocol):
    def __call__(
        self, query: InspectProductionObjectiveQuery
    ) -> ObjectiveInspectionView: ...
