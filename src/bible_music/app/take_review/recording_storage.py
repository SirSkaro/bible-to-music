from bible_music.domain.recording_storage import RecordingLimit

from .commands import SetRecordingLimitCommand
from .mapping.recording_storage import to_recording_storage_view
from .ports.outbound import (
    RecordingLimitWriter,
    RecordingStorageReader,
    WorkspaceDiskSpace,
)
from .queries import GetRecordingStorageQuery
from .views import RecordingStorageView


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
