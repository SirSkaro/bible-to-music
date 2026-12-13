from typing import Protocol

from ..commands import (
    ChooseKeeperCommand,
    DeletePassagePlanCommand,
    DeleteTakeCommand,
    ExportKeeperCommand,
    ExportWavCommand,
    ListenToTakeCommand,
    RecordRubricReviewCommand,
    RegisterRepairCommand,
    SetRecordingLimitCommand,
)
from ..queries import (
    BrowseTakesQuery,
    GetAuditionAudioQuery,
    GetFinalistsQuery,
    GetKeeperSelectionQuery,
    GetRecordingStorageQuery,
    GetSavedTakeReviewQuery,
    GetTakeQuery,
    ListSavedTakeReviewsQuery,
    PreviewPassagePlanDeletionQuery,
    PreviewTakeDeletionQuery,
)
from ..views import (
    AuditionAudioView,
    BrowseTakesView,
    DeletionImpactView,
    ExportWavView,
    FinalistListView,
    KeeperSelectionView,
    RecordingStorageView,
    RubricReviewView,
    SavedTakeReviewsView,
    TakeReviewView,
    TakeView,
)


class BrowseTakesPort(Protocol):
    def __call__(self, query: BrowseTakesQuery) -> BrowseTakesView:
        """List registered takes grouped by song passage."""
        ...


class GetRecordingStoragePort(Protocol):
    def __call__(self, query: GetRecordingStorageQuery) -> RecordingStorageView: ...


class SetRecordingLimitPort(Protocol):
    def __call__(self, command: SetRecordingLimitCommand) -> RecordingStorageView: ...


class PreviewTakeDeletionPort(Protocol):
    def __call__(self, query: PreviewTakeDeletionQuery) -> DeletionImpactView: ...


class DeleteTakePort(Protocol):
    def __call__(self, command: DeleteTakeCommand) -> DeletionImpactView: ...


class PreviewPassagePlanDeletionPort(Protocol):
    def __call__(
        self, query: PreviewPassagePlanDeletionQuery
    ) -> DeletionImpactView: ...


class DeletePassagePlanPort(Protocol):
    def __call__(self, command: DeletePassagePlanCommand) -> DeletionImpactView: ...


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


class RecordRubricReviewPort(Protocol):
    def __call__(self, command: RecordRubricReviewCommand) -> RubricReviewView: ...


class GetFinalistsPort(Protocol):
    def __call__(self, query: GetFinalistsQuery) -> FinalistListView: ...


class GetKeeperSelectionPort(Protocol):
    def __call__(self, query: GetKeeperSelectionQuery) -> KeeperSelectionView: ...


class ChooseKeeperPort(Protocol):
    def __call__(self, command: ChooseKeeperCommand) -> FinalistListView: ...


class ExportKeeperPort(Protocol):
    def __call__(self, command: ExportKeeperCommand) -> ExportWavView: ...
