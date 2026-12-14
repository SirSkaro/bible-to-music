from bible_music.app.deletion_impact import to_deletion_impact_view
from bible_music.app.views import DeletionImpactView

from .commands import DeletePassagePlanCommand
from .ports.outbound import PassagePlanDeletionPreview, PassagePlanDeletionWriter
from .queries import PreviewPassagePlanDeletionQuery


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
