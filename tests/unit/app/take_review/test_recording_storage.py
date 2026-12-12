from unittest.mock import create_autospec

import pytest

from bible_music.app.take_review.commands import SetRecordingLimitCommand
from bible_music.app.take_review.ports.outbound import (
    RecordingLimitWriter,
    RecordingStorageReader,
    WorkspaceDiskSpace,
)
from bible_music.app.take_review.queries import GetRecordingStorageQuery
from bible_music.app.take_review.recording_storage import (
    GetRecordingStorage,
    SetRecordingLimit,
)
from bible_music.app.take_review.views import (
    PassageRecordingUsageView,
    RecordingStorageView,
)
from bible_music.domain.recording_storage import (
    RecordingLimit,
    WorkspaceRecordingStorage,
)
from bible_music.domain.scripture import PassagePlanRevision

pytestmark = [pytest.mark.unit, pytest.mark.q2]


def test_producer_can_read_recording_usage_independently_from_disk_space() -> None:
    storage = create_autospec(RecordingStorageReader, instance=True)
    storage.read_recording_storage.return_value = WorkspaceRecordingStorage(
        RecordingLimit(100), 105, ((PassagePlanRevision("plan", "current"), 85),)
    )
    disk = create_autospec(WorkspaceDiskSpace, instance=True)
    disk.free_bytes.return_value = 2000

    view = GetRecordingStorage(storage, disk)(GetRecordingStorageQuery())

    assert view == RecordingStorageView(
        105, 100, 0, 5, 2000, (PassageRecordingUsageView("plan", "current", 85),)
    )


def test_producer_can_clear_the_limit_even_if_disk_space_is_unknown() -> None:
    writer = create_autospec(RecordingLimitWriter, instance=True)
    writer.set_recording_limit.return_value = WorkspaceRecordingStorage(
        RecordingLimit(None), 12, ()
    )
    disk = create_autospec(WorkspaceDiskSpace, instance=True)
    disk.free_bytes.return_value = None

    view = SetRecordingLimit(writer, disk)(SetRecordingLimitCommand(None))

    writer.set_recording_limit.assert_called_once_with(RecordingLimit(None))
    assert view == RecordingStorageView(12, None, None, 0, None, ())


def test_invalid_limit_leaves_the_saved_limit_alone() -> None:
    writer = create_autospec(RecordingLimitWriter, instance=True)
    disk = create_autospec(WorkspaceDiskSpace, instance=True)

    with pytest.raises(ValueError, match="Recording limit must be zero or greater"):
        SetRecordingLimit(writer, disk)(SetRecordingLimitCommand(-1))

    writer.set_recording_limit.assert_not_called()
