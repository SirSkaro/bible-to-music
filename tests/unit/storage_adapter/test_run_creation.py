from unittest.mock import Mock

import pytest

from bible_music.domain.production_run import (
    Generation,
    ProductionRun,
    RequestPrice,
    Reservation,
    RunLimits,
)
from bible_music.domain.recording_storage import (
    RecordingLimit,
    WorkspaceRecordingStorage,
)
from bible_music.domain.scripture import (
    PassagePlanRevision,
    ScriptureRange,
    SongPassage,
)
from bible_music.domain.usd import USD
from bible_music.storage_adapter.production_runs import SqliteProductionRuns

pytestmark = [pytest.mark.unit, pytest.mark.q1]


def test_adding_a_run_with_existing_reservations_fails_before_writing() -> None:
    song = SongPassage(
        PassagePlanRevision("plan", "1"), ScriptureRange("edition", 3, 9)
    )
    pair = Reservation("pair", RequestPrice(USD(300)), Generation(song, 2))
    run = ProductionRun.create(RunLimits(USD(1_000), 6, 1))
    used = run.reserve(pair, WorkspaceRecordingStorage(RecordingLimit(None), 0, ()))
    connect = Mock()
    with pytest.raises(ValueError, match="empty"):
        SqliteProductionRuns(connect).add(used)
    connect.assert_not_called()
