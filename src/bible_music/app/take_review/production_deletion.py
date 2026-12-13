from .commands import DeletePassagePlanCommand, DeleteTakeCommand
from .mapping.production_deletion import to_deletion_impact_view
from .ports.outbound import (
    PassagePlanDeletionPreview,
    PassagePlanDeletionWriter,
    TakeDeletionPreview,
    TakeDeletionWriter,
)
from .queries import PreviewPassagePlanDeletionQuery, PreviewTakeDeletionQuery
from .views import DeletionImpactView


class PreviewTakeDeletion:
    def __init__(self, storage: TakeDeletionPreview) -> None:
        self._storage = storage

    def __call__(self, query: PreviewTakeDeletionQuery) -> DeletionImpactView:
        return to_deletion_impact_view(
            self._storage.preview_take_deletion(query.take_id)
        )


class DeleteTake:
    def __init__(self, storage: TakeDeletionWriter) -> None:
        self._storage = storage

    def __call__(self, command: DeleteTakeCommand) -> DeletionImpactView:
        return to_deletion_impact_view(self._storage.delete_take(command.take_id))


class PreviewPassagePlanDeletion:
    def __init__(self, storage: PassagePlanDeletionPreview) -> None:
        self._storage = storage

    def __call__(self, query: PreviewPassagePlanDeletionQuery) -> DeletionImpactView:
        return to_deletion_impact_view(
            self._storage.preview_passage_plan_deletion(query.plan_revision)
        )


class DeletePassagePlan:
    def __init__(self, storage: PassagePlanDeletionWriter) -> None:
        self._storage = storage

    def __call__(self, command: DeletePassagePlanCommand) -> DeletionImpactView:
        return to_deletion_impact_view(
            self._storage.delete_passage_plan(command.plan_revision)
        )
