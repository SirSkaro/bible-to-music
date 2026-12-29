"""Record the producer's intention without granting execution authority."""

from bible_music.domain.production_objective import ProductionObjective

from .commands import SaveProductionObjectiveCommand
from .mapping.objective import generator_view, objective_view
from .ports.outbound import GeneratorPreference, ObjectiveReader, ObjectiveWriter
from .queries import InspectProductionObjectiveQuery
from .views import ObjectiveInspectionView, ProductionObjectiveView


class SaveProductionObjective:
    def __init__(self, writer: ObjectiveWriter) -> None:
        self._writer = writer

    def __call__(
        self, command: SaveProductionObjectiveCommand
    ) -> ProductionObjectiveView:
        objective = ProductionObjective.create(
            command.song,
            command.approval,
            command.generator,
            command.performances,
            command.automatic_review,
        )
        self._writer.save_objective(objective)
        return objective_view(objective)


class InspectProductionObjective:
    def __init__(
        self, reader: ObjectiveReader, preference: GeneratorPreference
    ) -> None:
        self._reader = reader
        self._preference = preference

    def __call__(
        self, query: InspectProductionObjectiveQuery
    ) -> ObjectiveInspectionView:
        saved = self._reader.latest_objective(query.song)
        return ObjectiveInspectionView(
            generator_view(self._preference.current()),
            objective_view(saved) if saved else None,
        )
