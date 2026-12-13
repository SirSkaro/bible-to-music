from bible_music.domain.recording_storage import (
    ProductionDeletion,
    WorkspaceRecordingStorage,
)

from ..views import (
    ArrangementRevisionView,
    PassageRecordingUsageView,
    ProductionDeletionView,
    RecordingStorageView,
    TakeAudioReferenceView,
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


def to_production_deletion_view(deletion: ProductionDeletion) -> ProductionDeletionView:
    return ProductionDeletionView(
        take_ids=deletion.take_ids,
        audio_revisions=tuple(
            TakeAudioReferenceView(audio.take_id, audio.revision)
            for audio in deletion.audio_revisions
        ),
        removed_arrangements=tuple(
            ArrangementRevisionView(arrangement.arrangement_id, arrangement.revision)
            for arrangement in deletion.removed_arrangements
        ),
        retained_arrangements=tuple(
            ArrangementRevisionView(arrangement.arrangement_id, arrangement.revision)
            for arrangement in deletion.retained_arrangements
        ),
        blind_review_ids=deletion.blind_review_ids,
        rubric_review_ids=deletion.rubric_review_ids,
        finalist_list_ids=deletion.finalist_list_ids,
        recording_bytes=deletion.recording_bytes,
    )
