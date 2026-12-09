from typing import Protocol

from ..commands import ExportWavCommand, ListenToTakeCommand
from ..queries import (
    BrowseTakesQuery,
    GetAuditionAudioQuery,
    GetSavedTakeReviewQuery,
    GetTakeQuery,
    ListSavedTakeReviewsQuery,
)
from ..views import (
    AuditionAudioView,
    BrowseTakesView,
    ExportWavView,
    SavedTakeReviewsView,
    TakeReviewView,
    TakeView,
)


class BrowseTakesPort(Protocol):
    def __call__(self, query: BrowseTakesQuery) -> BrowseTakesView:
        """List registered takes grouped by song passage."""
        ...


class GetTakePort(Protocol):
    def __call__(self, query: GetTakeQuery) -> TakeView:
        """Read a registered take with its original audio and exact arrangement."""
        ...


class ListenToTakePort(Protocol):
    def __call__(self, command: ListenToTakeCommand) -> TakeReviewView:
        """Listen blind to the exact audio revision and record its review."""
        ...


class GetSavedTakeReviewPort(Protocol):
    def __call__(self, query: GetSavedTakeReviewQuery) -> TakeReviewView:
        """Read the recorded assessment by review ID."""
        ...


class GetAuditionAudioPort(Protocol):
    def __call__(self, query: GetAuditionAudioQuery) -> AuditionAudioView:
        """Load verified WAV bytes for the exact audio revision."""
        ...


class ListSavedTakeReviewsPort(Protocol):
    def __call__(self, query: ListSavedTakeReviewsQuery) -> SavedTakeReviewsView:
        """Read review summaries for one exact audio revision."""
        ...


class ExportWavPort(Protocol):
    def __call__(self, command: ExportWavCommand) -> ExportWavView:
        """Export an exact audio revision to the producer's chosen path."""
        ...
