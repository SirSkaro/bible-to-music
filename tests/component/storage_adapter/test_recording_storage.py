from contextlib import nullcontext
from importlib.resources import files
from sqlite3 import Connection

import pytest

from bible_music.domain.arrangement import ArrangementRevision
from bible_music.domain.recording_storage import (
    RecordingLimit,
    WorkspaceRecordingStorage,
)
from bible_music.domain.scripture import (
    PassagePlanRevision,
    ScriptureRange,
    SongPassage,
)
from bible_music.storage_adapter.recording_storage import SqliteRecordingStorage
from bible_music.storage_adapter.sqlite import (
    initialize_schema,
    migrate,
    write_transaction,
)
from tests.fixtures.verse import seed_verse_revision

pytestmark = [pytest.mark.component, pytest.mark.q1]


def test_upgraded_workspace_counts_all_stored_revisions_and_saves_its_limit(
    connection: Connection,
) -> None:
    directory = files("bible_music.storage_adapter").joinpath("migrations")
    previous_migrations = sorted(
        (entry for entry in directory.iterdir() if entry.name[:4].isdigit()),
        key=lambda entry: entry.name,
    )[:14]
    migrate(
        connection,
        tuple(entry.read_text(encoding="utf-8") for entry in previous_migrations),
    )
    with write_transaction(connection):
        for revision, plan in (("1", "approved"), ("2", "earlier")):
            song = SongPassage(
                PassagePlanRevision("plan", plan), ScriptureRange("edition", 0, 1)
            )
            seed_verse_revision(
                connection,
                ArrangementRevision("arrangement", revision),
                song,
                ("sing.",),
            )
        connection.executescript("""
            INSERT INTO arrangement_placements (
                arrangement_id, arrangement_revision, position, section, voice,
                source_start, source_stop, repeat
            ) SELECT arrangement_id, revision, 0, 'verse', 'lead', 0, 1, 0 FROM arrangement_revisions;
            INSERT INTO registered_takes VALUES
                ('current', 'original', 'arrangement', '1'),
                ('earlier', 'original', 'arrangement', '2');
            INSERT INTO take_audio_revisions VALUES
                ('current', 'original', lower(hex(zeroblob(32))), X'010203'),
                ('current', 'repair', lower(hex(zeroblob(32))), X'0102030405'),
                ('earlier', 'original', lower(hex(zeroblob(32))), X'0102');
            INSERT INTO take_audio_repairs (take_id, revision, parent_revision, duration_ms, join_cues_ms)
            VALUES ('current', 'repair', 'original', 5, '[]');
            """)

    initialize_schema(connection)
    with write_transaction(connection):
        connection.executescript("""
            INSERT INTO passage_plans (
                plan_id, plan_revision, edition, source_reference, source_start,
                source_stop, permitted_ending, require_verse_end, translation,
                source_text, source_words
            ) VALUES ('plan', 'approved', 'edition', 'Example 1:1', 0, 1, 'ANY_WORD', 0,
                      'Studio translation', '1 sing.', '[["sing.", "Example 1:1", "SENTENCE", true]]');
            INSERT INTO planned_song_passages VALUES ('plan', 'approved', 0, 1, 'SENTENCE', 1, 0);
            """)
    store = SqliteRecordingStorage(lambda: nullcontext(connection))
    by_passage_plan = ((PassagePlanRevision("plan", "approved"), 8),)

    assert store.read_recording_storage() == WorkspaceRecordingStorage(
        RecordingLimit(None), 10, by_passage_plan
    )
    limited = WorkspaceRecordingStorage(RecordingLimit(9), 10, by_passage_plan)
    assert store.set_recording_limit(RecordingLimit(9)) == limited
    assert store.read_recording_storage() == limited
    assert store.set_recording_limit(RecordingLimit(None)).limit == RecordingLimit(None)


def test_empty_workspace_can_be_limited_to_zero_bytes(connection: Connection) -> None:
    initialize_schema(connection)
    store = SqliteRecordingStorage(lambda: nullcontext(connection))

    assert store.read_recording_storage() == WorkspaceRecordingStorage(
        RecordingLimit(None), 0, ()
    )
    assert store.set_recording_limit(RecordingLimit(0)) == WorkspaceRecordingStorage(
        RecordingLimit(0), 0, ()
    )
    with pytest.raises(ValueError, match="The recording limit is too large"):
        store.set_recording_limit(RecordingLimit(2**63))
    assert store.read_recording_storage().limit == RecordingLimit(0)
