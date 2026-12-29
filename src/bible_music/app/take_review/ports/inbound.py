from typing import Protocol

from bible_music.app.views import DeletionImpactView

from ..commands import (
    ChooseKeeperCommand,
    CleanUpSongPassageCommand,
    DeleteTakeCommand,
    ExportKeeperCommand,
    ExportWavCommand,
    ListenToTakeCommand,
    RecordRubricReviewCommand,
    RegisterRepairCommand,
    ResumeAutomaticReviewCommand,
    SetRecordingLimitCommand,
)
from ..queries import (
    BrowseExistingTakesQuery,
    BrowseSongPassageTakesQuery,
    GetAudioRevisionQuery,
    GetAuditionAudioQuery,
    GetFinalistsQuery,
    GetKeeperSelectionQuery,
    GetRecordingStorageQuery,
    GetSavedTakeReviewQuery,
    GetTakeQuery,
    ListPendingReviewsQuery,
    ListSavedTakeReviewsQuery,
    PreviewSongPassageCleanupQuery,
    PreviewTakeDeletionQuery,
)
from ..views import (
    AuditionAudioView,
    AutomaticReviewView,
    BrowseTakesView,
    ExportWavView,
    FinalistListView,
    KeeperSelectionView,
    PendingReviewsView,
    RecordingStorageView,
    RubricReviewView,
    SavedKeeperView,
    SavedTakeReviewsView,
    SongPassageCleanupView,
    TakeReviewView,
    TakeView,
)


class BrowseExistingTakesPort(Protocol):
    def __call__(self, query: BrowseExistingTakesQuery) -> BrowseTakesView:
        """List registered takes outside the saved song passages."""
        ...


class BrowseSongPassageTakesPort(Protocol):
    def __call__(self, query: BrowseSongPassageTakesQuery) -> BrowseTakesView:
        """List registered takes for the exact song passage."""
        ...


class GetRecordingStoragePort(Protocol):
    def __call__(self, query: GetRecordingStorageQuery) -> RecordingStorageView: ...


class SetRecordingLimitPort(Protocol):
    def __call__(self, command: SetRecordingLimitCommand) -> RecordingStorageView: ...


class PreviewTakeDeletionPort(Protocol):
    def __call__(self, query: PreviewTakeDeletionQuery) -> DeletionImpactView: ...


class DeleteTakePort(Protocol):
    def __call__(self, command: DeleteTakeCommand) -> DeletionImpactView: ...


class PreviewSongPassageCleanupPort(Protocol):
    def __call__(
        self, query: PreviewSongPassageCleanupQuery
    ) -> SongPassageCleanupView: ...


class CleanUpSongPassagePort(Protocol):
    def __call__(self, command: CleanUpSongPassageCommand) -> DeletionImpactView: ...


class GetTakePort(Protocol):
    def __call__(self, query: GetTakeQuery) -> TakeView:
        """Read the registered take at its original revision."""
        ...


class GetAudioRevisionPort(Protocol):
    def __call__(self, query: GetAudioRevisionQuery) -> TakeView:
        """Read the exact selected audio revision and its take and arrangement facts."""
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


class RecordRubricReviewPort(Protocol):
    def __call__(self, command: RecordRubricReviewCommand) -> RubricReviewView: ...


class GetFinalistsPort(Protocol):
    def __call__(self, query: GetFinalistsQuery) -> FinalistListView: ...


class GetKeeperSelectionPort(Protocol):
    def __call__(self, query: GetKeeperSelectionQuery) -> KeeperSelectionView: ...


class ChooseKeeperPort(Protocol):
    def __call__(self, command: ChooseKeeperCommand) -> SavedKeeperView: ...


class ExportKeeperPort(Protocol):
    def __call__(self, command: ExportKeeperCommand) -> ExportWavView: ...


class ListPendingReviewsPort(Protocol):
    def __call__(self, query: ListPendingReviewsQuery) -> PendingReviewsView: ...


class ResumeAutomaticReviewPort(Protocol):
    def __call__(
        self, command: ResumeAutomaticReviewCommand
    ) -> AutomaticReviewView: ...
