from typing import Protocol

from bible_music.app.views import DeletionImpactView

from ..commands import DeletePassagePlanCommand, SavePassageCommand
from ..queries import (
    ListPassagesQuery,
    PreviewPassagePlanDeletionQuery,
    PreviewPassageQuery,
    ProposeSongBoundariesQuery,
)
from ..views import (
    ListPassagesView,
    PassagePlanDeletionView,
    PassagePlanPreviewView,
    SavedPassageView,
)


class PreviewPassagePort(Protocol):
    def __call__(self, query: PreviewPassageQuery) -> PassagePlanPreviewView:
        """Preview boundaries for a source passage in the selected edition."""
        ...


class ProposeSongBoundariesPort(Protocol):
    def __call__(self, query: ProposeSongBoundariesQuery) -> PassagePlanPreviewView:
        """Ask the offline artist to propose additional cuts around fixed pins."""
        ...


class SavePassagePort(Protocol):
    def __call__(self, command: SavePassageCommand) -> SavedPassageView:
        """Approve and save a valid passage plan."""
        ...


class ListPassagesPort(Protocol):
    def __call__(self, query: ListPassagesQuery) -> ListPassagesView:
        """List workspace passages with keeper progress."""
        ...


class PreviewPassagePlanDeletionPort(Protocol):
    def __call__(
        self, query: PreviewPassagePlanDeletionQuery
    ) -> PassagePlanDeletionView: ...


class DeletePassagePlanPort(Protocol):
    def __call__(self, command: DeletePassagePlanCommand) -> DeletionImpactView: ...
