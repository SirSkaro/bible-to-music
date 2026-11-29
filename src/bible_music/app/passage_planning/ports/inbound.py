from typing import Protocol

from ..queries import PreviewPassageQuery
from ..views import PassagePlanPreviewView


class PreviewPassagePort(Protocol):
    def __call__(self, query: PreviewPassageQuery) -> PassagePlanPreviewView:
        """Preview boundaries for a source passage in the selected edition."""
        ...
