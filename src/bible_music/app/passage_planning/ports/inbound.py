from typing import Protocol

from ..commands import SavePassageCommand
from ..queries import ListPassagesQuery, PreviewPassageQuery
from ..views import ListPassagesView, PassagePlanPreviewView, SavedPassageView


class PreviewPassagePort(Protocol):
    def __call__(self, query: PreviewPassageQuery) -> PassagePlanPreviewView:
        """Preview boundaries for a source passage in the selected edition."""
        ...


class SavePassagePort(Protocol):
    def __call__(self, command: SavePassageCommand) -> SavedPassageView:
        """Approve and save a valid passage plan."""
        ...


class ListPassagesPort(Protocol):
    def __call__(self, query: ListPassagesQuery) -> ListPassagesView:
        """List workspace passages with keeper progress."""
        ...
