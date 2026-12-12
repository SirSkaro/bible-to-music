from pathlib import Path
from sqlite3 import OperationalError
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from bible_music.app.take_review.errors import TakeReviewStorageError
from bible_music.domain.recording_storage import RecordingLimit
from bible_music.storage_adapter.recording_storage import (
    LocalWorkspaceDiskSpace,
    SqliteRecordingStorage,
)

pytestmark = [pytest.mark.unit, pytest.mark.q1]


def test_unavailable_database_reports_the_failed_storage_operation() -> None:
    store = SqliteRecordingStorage(Mock(side_effect=OperationalError("unavailable")))

    with pytest.raises(
        TakeReviewStorageError, match="Could not read workspace recording usage"
    ):
        store.read_recording_storage()
    with pytest.raises(
        TakeReviewStorageError, match="Could not save the workspace recording limit"
    ):
        store.set_recording_limit(RecordingLimit(20))


def test_disk_space_is_measured_on_the_workspace_database_volume(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    database = tmp_path / "workspace.sqlite"
    usage = Mock(return_value=SimpleNamespace(free=12345))
    monkeypatch.setattr(
        "bible_music.storage_adapter.recording_storage.disk_usage", usage
    )

    assert LocalWorkspaceDiskSpace(database).free_bytes() == 12345
    usage.assert_called_once_with(database)


def test_unavailable_workspace_volume_has_unknown_disk_space(tmp_path: Path) -> None:
    assert LocalWorkspaceDiskSpace(tmp_path / "missing.sqlite").free_bytes() is None
