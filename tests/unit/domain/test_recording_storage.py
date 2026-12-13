from dataclasses import FrozenInstanceError

import pytest

from bible_music.domain.recording_storage import (
    ProductionDeletion,
    RecordingLimit,
    WorkspaceRecordingStorage,
)

pytestmark = [pytest.mark.unit, pytest.mark.q1]


@pytest.mark.parametrize(
    ("used", "limit", "admitted", "remaining", "overage"),
    [
        (99, 100, True, 1, 0),
        (100, 100, False, 0, 0),
        (101, 100, False, 0, 1),
        (0, 0, False, 0, 0),
        (101, None, True, None, 0),
    ],
)
def test_workspace_admits_a_new_take_only_while_below_its_recording_limit(
    used: int, limit: int | None, admitted: bool, remaining: int | None, overage: int
) -> None:
    storage = WorkspaceRecordingStorage(RecordingLimit(limit), used, ())

    assert storage.admits_new_take is admitted
    assert storage.remaining_bytes == remaining
    assert storage.overage_bytes == overage


def test_recording_limit_cannot_be_negative() -> None:
    with pytest.raises(ValueError, match="Recording limit must be zero or greater"):
        RecordingLimit(-1)


def test_admission_uses_an_immutable_snapshot_of_usage_and_limit() -> None:
    limit = RecordingLimit(100)
    storage = WorkspaceRecordingStorage(limit, 99, ())

    with pytest.raises(FrozenInstanceError):
        limit.bytes = 0
    with pytest.raises(FrozenInstanceError):
        storage.used_bytes = 101


def test_a_production_deletion_has_an_immutable_recording_size() -> None:
    deletion = ProductionDeletion(("take-to-delete",), (), (), (), (), (), (), 180)

    with pytest.raises(FrozenInstanceError):
        deletion.recording_bytes = 0
