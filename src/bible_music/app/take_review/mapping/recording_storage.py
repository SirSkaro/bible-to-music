from bible_music.domain.recording_storage import WorkspaceRecordingStorage

from ..views import (
    PassageRecordingUsageView,
    RecordingStorageView,
)


def to_recording_storage_view(
    storage: WorkspaceRecordingStorage, free_disk_bytes: int | None
) -> RecordingStorageView:
    return RecordingStorageView(
        storage.used_bytes,
        storage.limit.bytes,
        storage.remaining_bytes,
        storage.overage_bytes,
        free_disk_bytes,
        tuple(
            PassageRecordingUsageView(plan.plan_id, plan.revision, used_bytes)
            for plan, used_bytes in storage.passage_plan_bytes
        ),
    )
