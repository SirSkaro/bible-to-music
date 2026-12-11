from typing import Protocol

from ..commands import ExportWavCommand, ListenToTakeCommand, RegisterRepairCommand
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
        """Read the registered take at the selected revision and its exact arrangement."""
        ...


class RegisterRepairPort(Protocol):
    def __call__(self, command: RegisterRepairCommand) -> TakeView:
        """Register a repair WAV under its parent and return the updated take."""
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
