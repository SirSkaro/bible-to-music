from bible_music.domain.recording_storage import RecordingLimit

from .commands import DeleteProductionDataCommand, SetRecordingLimitCommand
from .mapping.recording_storage import (
    to_production_deletion_view,
    to_recording_storage_view,
)
from .ports.outbound import (
    ProductionDeletionReader,
    ProductionDeletionWriter,
    RecordingLimitWriter,
    RecordingStorageReader,
    WorkspaceDiskSpace,
)
from .queries import GetRecordingStorageQuery, PreviewProductionDeletionQuery
from .views import ProductionDeletionView, RecordingStorageView


class GetRecordingStorage:
    def __init__(
        self, storage: RecordingStorageReader, disk: WorkspaceDiskSpace
    ) -> None:
        self._storage = storage
        self._disk = disk

    def __call__(self, query: GetRecordingStorageQuery) -> RecordingStorageView:
        return to_recording_storage_view(
            self._storage.read_recording_storage(), self._disk.free_bytes()
        )


class SetRecordingLimit:
    def __init__(self, storage: RecordingLimitWriter, disk: WorkspaceDiskSpace) -> None:
        self._storage = storage
        self._disk = disk

    def __call__(self, command: SetRecordingLimitCommand) -> RecordingStorageView:
        storage = self._storage.set_recording_limit(RecordingLimit(command.limit_bytes))
        return to_recording_storage_view(storage, self._disk.free_bytes())


class PreviewProductionDeletion:
    def __init__(self, storage: ProductionDeletionReader) -> None:
        self._storage = storage

    def __call__(self, query: PreviewProductionDeletionQuery) -> ProductionDeletionView:
        return to_production_deletion_view(self._storage.preview_deletion(query.target))


class DeleteProductionData:
    def __init__(self, storage: ProductionDeletionWriter) -> None:
        self._storage = storage

    def __call__(self, command: DeleteProductionDataCommand) -> ProductionDeletionView:
        return to_production_deletion_view(
            self._storage.delete_production_data(command.target)
        )
