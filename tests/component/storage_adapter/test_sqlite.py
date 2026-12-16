import sqlite3
from contextlib import nullcontext
from hashlib import sha256
from pathlib import Path

import pytest

from bible_music.domain.arrangement import ArrangementRevision
from bible_music.domain.scripture import (
    PassagePlanRevision,
    ScriptureRange,
    SongPassage,
)
from bible_music.domain.take import AudioRevisionRef
from bible_music.storage_adapter.sqlite import (
    UnsupportedSchemaVersion,
    initialize_schema,
    write_transaction,
)
from bible_music.storage_adapter.takes import SqliteTakeStore
from bible_music.storage_adapter.wavpack import WavPackCodec
from tests.fixtures.verse import seed_verse_arrangement

pytestmark = [pytest.mark.component, pytest.mark.q1]


@pytest.mark.parametrize(
    "autocommit",
    [True, sqlite3.LEGACY_TRANSACTION_CONTROL],
    ids=["adapter", "sqlite-default"],
)
def test_interrupted_initialization_leaves_an_empty_workspace_that_can_be_retried(
    connection: sqlite3.Connection, autocommit: bool | int
) -> None:
    def deny_trigger(action: int, *_: str | None) -> int:
        if action == sqlite3.SQLITE_CREATE_TRIGGER:
            return sqlite3.SQLITE_DENY
        return sqlite3.SQLITE_OK

    connection.autocommit = autocommit
    connection.set_authorizer(deny_trigger)
    with pytest.raises(sqlite3.DatabaseError, match="not authorized"):
        initialize_schema(connection)
    connection.set_authorizer(None)

    assert connection.autocommit == autocommit
    assert connection.execute("SELECT name FROM sqlite_schema").fetchall() == []
    initialize_schema(connection)
    assert connection.autocommit == autocommit
    assert connection.execute("SELECT * FROM registered_takes").fetchall() == []


def test_initialization_cannot_commit_the_callers_unfinished_work(
    connection: sqlite3.Connection,
) -> None:
    connection.execute("BEGIN")
    connection.execute("CREATE TABLE unfinished (id INTEGER)")

    with pytest.raises(sqlite3.OperationalError, match="before starting a transaction"):
        initialize_schema(connection)

    connection.execute("ROLLBACK")
    assert connection.execute("SELECT name FROM sqlite_schema").fetchall() == []


def test_sqlite_requires_a_review_creation_date(
    connection: sqlite3.Connection,
) -> None:
    initialize_schema(connection)

    with pytest.raises(sqlite3.IntegrityError, match=r"NOT NULL.*created_at"):
        connection.execute("""
            INSERT INTO take_reviews (
                review_id, take_id, audio_revision, arrangement_id, arrangement_revision,
                listener, evidence_source, outcome
            ) VALUES ('review', 'take', 'original', 'arrangement', '1',
                      'listener', 'FULL_MIX', 'MATCH')
            """)


@pytest.mark.parametrize("marker", ["user_version", "application_id"])
def test_a_database_marked_by_another_application_is_not_empty(
    connection: sqlite3.Connection, marker: str
) -> None:
    connection.execute(f"PRAGMA {marker} = 19")
    before = connection.serialize()

    with pytest.raises(UnsupportedSchemaVersion, match="new workspace"):
        initialize_schema(connection)

    assert connection.serialize() == before


def test_an_unrelated_database_is_left_untouched(
    connection: sqlite3.Connection,
) -> None:
    connection.executescript("""
        CREATE TABLE recordings (wav BLOB NOT NULL);
        INSERT INTO recordings VALUES (X'52494646');
        """)
    before = connection.serialize()

    with pytest.raises(UnsupportedSchemaVersion, match="new workspace"):
        initialize_schema(connection)

    assert connection.serialize() == before


def test_a_current_workspace_with_an_earlier_version_stamp_reopens_unchanged(
    connection: sqlite3.Connection,
) -> None:
    initialize_schema(connection)
    connection.executescript("""
        PRAGMA user_version = 18;
        UPDATE workspace_recording_limit SET limit_bytes = 0;
        ANALYZE;
        """)
    before = connection.serialize()

    initialize_schema(connection)

    assert connection.serialize() == before


@pytest.mark.parametrize(
    "damage",
    [
        pytest.param("PRAGMA application_id = 42", id="another-application"),
        pytest.param(
            "ALTER TABLE arrangement_revisions DROP COLUMN structure",
            id="missing-treatment",
        ),
        pytest.param(
            "DROP INDEX take_reviews_exact_evidence", id="missing-evidence-key"
        ),
        pytest.param("DROP VIEW rubric_review_details", id="missing-review-view"),
        pytest.param(
            "CREATE TRIGGER reset_limit AFTER INSERT ON registered_takes "
            "BEGIN UPDATE workspace_recording_limit SET limit_bytes = NULL; END;",
            id="unexpected-trigger",
        ),
        pytest.param(
            "DROP TRIGGER track_passage_repair;"
            "CREATE TRIGGER track_passage_repair AFTER INSERT ON take_audio_repairs "
            "BEGIN SELECT 1; END;",
            id="changed-activity-trigger",
        ),
        pytest.param("DELETE FROM workspace_recording_limit", id="missing-limit-row"),
    ],
)
def test_an_incompatible_workspace_is_rejected_without_changing_it(
    connection: sqlite3.Connection, damage: str
) -> None:
    initialize_schema(connection)
    connection.executescript(damage)
    before = connection.serialize()

    with pytest.raises(UnsupportedSchemaVersion, match="new workspace"):
        initialize_schema(connection)

    assert connection.serialize() == before


EXAMPLE_SONG = SongPassage(
    PassagePlanRevision("plan", "1"), ScriptureRange("edition", 0, 1)
)
VERSE = ArrangementRevision("arrangement", "1")


def test_take_without_original_wav_rolls_back_and_can_be_registered_again(
    connection: sqlite3.Connection,
) -> None:
    initialize_schema(connection)
    seed_verse_arrangement(connection, VERSE, EXAMPLE_SONG, ("sing",))
    insert_take = (
        "INSERT INTO registered_takes VALUES ('take', 'original', 'arrangement', '1')"
    )

    with (
        pytest.raises(sqlite3.IntegrityError, match="FOREIGN KEY constraint failed"),
        write_transaction(connection),
    ):
        connection.execute(insert_take)

    wav = (
        Path(__file__).parents[2] / "fixtures/replays/repeated-chorus/take.wav"
    ).read_bytes()
    with write_transaction(connection):
        connection.execute(insert_take)
        connection.execute(
            """
            INSERT INTO take_audio_revisions (take_id, revision, sha256, payload)
            VALUES ('take', 'original', ?, ?)
            """,
            (sha256(wav).hexdigest(), WavPackCodec().encode(wav)),
        )

    store = SqliteTakeStore(lambda: nullcontext(connection), WavPackCodec())
    assert store.read_audio(AudioRevisionRef("take", "original")) == wav
