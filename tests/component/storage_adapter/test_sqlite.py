import sqlite3
from contextlib import nullcontext
from hashlib import sha256
from importlib.resources import files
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
    migrate,
    write_transaction,
)
from bible_music.storage_adapter.takes import SqliteTakeStore
from bible_music.storage_adapter.wavpack import WavPackCodec
from tests.fixtures.verse import seed_verse_arrangement, seed_verse_revision

pytestmark = [pytest.mark.component, pytest.mark.q1]

CREATE_REVIEWS = """
CREATE TABLE reviews (id TEXT PRIMARY KEY);
INSERT INTO reviews VALUES ('first');
"""
ADD_REVIEW = "INSERT INTO reviews VALUES ('second');"


def test_pending_migrations_apply_in_order_and_run_once(
    connection: sqlite3.Connection,
) -> None:
    migrate(connection, (CREATE_REVIEWS, ADD_REVIEW))
    (version,) = connection.execute("PRAGMA user_version").fetchone()
    assert version == 2
    migrate(connection, (CREATE_REVIEWS, ADD_REVIEW))
    assert [
        row["id"] for row in connection.execute("SELECT id FROM reviews ORDER BY id")
    ] == ["first", "second"]


def test_failed_migration_leaves_the_prior_version_and_data_intact(
    connection: sqlite3.Connection,
) -> None:
    bad_migration = ADD_REVIEW + "INSERT INTO missing_table VALUES ('third');"

    with pytest.raises(sqlite3.OperationalError, match="no such table: missing_table"):
        migrate(connection, (CREATE_REVIEWS, bad_migration))

    (version,) = connection.execute("PRAGMA user_version").fetchone()
    assert version == 1
    assert [row["id"] for row in connection.execute("SELECT id FROM reviews")] == [
        "first"
    ]

    migrate(connection, (CREATE_REVIEWS, ADD_REVIEW))
    (version,) = connection.execute("PRAGMA user_version").fetchone()
    assert version == 2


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


@pytest.mark.parametrize("version", [-1, 19])
def test_an_incompatible_version_is_rejected_before_startup_writes(
    connection: sqlite3.Connection, version: int
) -> None:
    connection.execute(f"PRAGMA user_version = {version}")

    with pytest.raises(
        UnsupportedSchemaVersion, match=f"version {version} is incompatible"
    ):
        initialize_schema(connection)

    assert tuple(connection.execute("PRAGMA user_version").fetchone()) == (version,)
    assert connection.execute("SELECT name FROM sqlite_master").fetchall() == []


def test_workspace_without_treatments_requires_a_fresh_database(
    connection: sqlite3.Connection,
) -> None:
    connection.executescript("""
        CREATE TABLE arrangement_revisions (arrangement_id TEXT, revision TEXT);
        INSERT INTO arrangement_revisions VALUES ('chorus', '1');
        PRAGMA user_version = 18;
        """)

    with pytest.raises(UnsupportedSchemaVersion, match="new workspace"):
        initialize_schema(connection)

    assert tuple(
        connection.execute("SELECT * FROM arrangement_revisions").fetchone()
    ) == ("chorus", "1")


def test_a_workspace_with_plans_without_supplied_text_requires_a_fresh_database(
    connection: sqlite3.Connection,
) -> None:
    directory = files("bible_music.storage_adapter").joinpath("migrations")
    previous = sorted(
        entry.name for entry in directory.iterdir() if entry.name.endswith(".sql")
    )[:15]
    migrate(
        connection,
        tuple(
            directory.joinpath(name).read_text(encoding="utf-8") for name in previous
        ),
    )
    connection.execute("""
        INSERT INTO passage_plans VALUES
            ('plan', '1', 'edition', 'Titus 1:1', 0, 1, 'ANY_WORD', 0)
        """)

    with pytest.raises(
        sqlite3.IntegrityError, match="passage plans without supplied Scripture"
    ):
        initialize_schema(connection)

    assert tuple(connection.execute("PRAGMA user_version").fetchone()) == (15,)
    assert (
        connection.execute("SELECT source_reference FROM passage_plans").fetchone()[0]
        == "Titus 1:1"
    )


EXAMPLE_SONG = SongPassage(
    PassagePlanRevision("plan", "1"), ScriptureRange("edition", 0, 1)
)
VERSE = ArrangementRevision("arrangement", "1")


def test_upgrade_preserves_an_external_wav_database_when_it_cannot_migrate(
    connection: sqlite3.Connection,
) -> None:
    directory = files("bible_music.storage_adapter").joinpath("migrations")
    migrate(
        connection,
        tuple(
            directory.joinpath(name).read_text(encoding="utf-8")
            for name in ("0001_create_take_reviews.sql", "0002_register_takes.sql")
        ),
    )
    seed_verse_revision(connection, VERSE, EXAMPLE_SONG, ("sing",))
    connection.executescript("""
        INSERT INTO registered_takes VALUES
            ('take', 'revision', 'arrangement', '1', '/recordings/old.wav');
        """)

    with pytest.raises(sqlite3.IntegrityError, match="external WAV paths"):
        initialize_schema(connection)

    assert tuple(connection.execute("PRAGMA user_version").fetchone()) == (2,)
    (location,) = connection.execute(
        "SELECT wav_location FROM registered_takes"
    ).fetchone()
    assert location == "/recordings/old.wav"


def test_opening_a_workspace_with_legacy_recordings_requires_a_fresh_database(
    connection: sqlite3.Connection,
) -> None:
    directory = files("bible_music.storage_adapter").joinpath("migrations")
    migrate(
        connection,
        tuple(
            directory.joinpath(name).read_text(encoding="utf-8")
            for name in (
                "0001_create_take_reviews.sql",
                "0002_register_takes.sql",
                "0003_store_audio_revisions.sql",
                "0004_store_wavpack.sql",
            )
        ),
    )
    seed_verse_revision(connection, VERSE, EXAMPLE_SONG, ("sing",))
    wav = (
        Path(__file__).parents[2] / "fixtures/replays/repeated-chorus/take.wav"
    ).read_bytes()
    with write_transaction(connection):
        connection.execute(
            "INSERT INTO registered_takes VALUES ('take', 'original', 'arrangement', '1')"
        )
        connection.execute(
            "INSERT INTO take_audio_revisions (take_id, revision, sha256, wav) "
            "VALUES ('take', 'original', ?, ?)",
            (sha256(wav).hexdigest(), wav),
        )

    with pytest.raises(sqlite3.IntegrityError, match="Open a new workspace database"):
        initialize_schema(connection)

    assert tuple(connection.execute("PRAGMA user_version").fetchone()) == (4,)
    (payload, encoding) = connection.execute(
        "SELECT wav, encoding FROM take_audio_revisions"
    ).fetchone()
    assert (payload, encoding) == (wav, "WAV")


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
