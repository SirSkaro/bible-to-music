from bible_music.app.deletion_impact import to_deletion_impact_view
from bible_music.app.views import DeletionImpactView

from .commands import DeleteTakeCommand
from .ports.outbound import TakeDeletionPreview, TakeDeletionWriter
from .queries import PreviewTakeDeletionQuery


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
