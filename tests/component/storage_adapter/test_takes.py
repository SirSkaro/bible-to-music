from contextlib import nullcontext
from sqlite3 import Connection

import pytest

from bible_music.domain.arrangement import ArrangementRevision, LyricPlacement
from bible_music.domain.scripture import (
    PassagePlanRevision,
    ScriptureRange,
    SongPassage,
)
from bible_music.domain.take import AudioRevisionRef, Take
from bible_music.storage_adapter.sqlite import initialize_schema
from bible_music.storage_adapter.takes import SqliteTakeStore

pytestmark = [pytest.mark.component, pytest.mark.q1]


@pytest.fixture
def store(connection: Connection) -> SqliteTakeStore:
    initialize_schema(connection)
    connection.executescript(
        """
        INSERT INTO arrangement_revisions VALUES
            ('joy', '1', 'source', '2', 'synthetic-1', 5, 8, '["sing", "for", "joy"]'),
            ('joy', '2', 'source', '3', 'synthetic-1', 5, 8, '["sing", "with", "joy"]');
        INSERT INTO arrangement_placements VALUES
            ('joy', '2', 2, 'chorus', 'harmony', 7, 8, 1),
            ('joy', '2', 0, 'verse', 'lead', 5, 7, 0),
            ('joy', '2', 1, 'chorus', 'lead', 7, 8, 0);
        INSERT INTO registered_takes VALUES
            ('first', 'audio-one', 'joy', '2', '/recordings/original.wav');
        """
    )
    return SqliteTakeStore(lambda: nullcontext(connection))


def test_registered_take_reopens_with_its_exact_arrangement_and_wav_location(
    store: SqliteTakeStore,
) -> None:
    audio = AudioRevisionRef("first", "audio-one")
    take, arrangement = store.load(audio)

    assert store.find_take_with_arrangement("first") == (take, arrangement)
    assert take.original_audio == audio
    assert take.arrangement_revision == ArrangementRevision("joy", "2")
    assert arrangement.revision == take.arrangement_revision
    assert arrangement.song_passage == SongPassage(
        PassagePlanRevision("source", "3"), ScriptureRange("synthetic-1", 5, 8)
    )
    assert arrangement.scripture_words == ("sing", "with", "joy")
    chorus = ScriptureRange("synthetic-1", 7, 8)
    assert arrangement.placements == (
        LyricPlacement("verse", "lead", ScriptureRange("synthetic-1", 5, 7)),
        LyricPlacement("chorus", "lead", chorus),
        LyricPlacement("chorus", "harmony", chorus, repeat=True),
    )
    assert store.wav_location(audio) == "/recordings/original.wav"


def test_take_lookup_reports_an_unknown_id(store: SqliteTakeStore) -> None:
    with pytest.raises(KeyError, match="missing"):
        store.find_take_with_arrangement("missing")


def test_browsing_lists_takes_by_the_passage_of_their_exact_arrangement_revision(
    connection: Connection, store: SqliteTakeStore
) -> None:
    connection.executescript("""
        INSERT INTO registered_takes VALUES
            ('second', 'audio-two', 'joy', '2', '/recordings/second.wav'),
            ('earlier-plan', 'audio-old', 'joy', '1', '/recordings/old.wav');
        PRAGMA query_only = ON;
        """)

    earlier = SongPassage(
        PassagePlanRevision("source", "2"), ScriptureRange("synthetic-1", 5, 8)
    )
    current = SongPassage(
        PassagePlanRevision("source", "3"), ScriptureRange("synthetic-1", 5, 8)
    )
    previous_arrangement = ArrangementRevision("joy", "1")
    current_arrangement = ArrangementRevision("joy", "2")
    assert store.list_registered_takes() == (
        (
            earlier,
            Take(previous_arrangement, AudioRevisionRef("earlier-plan", "audio-old")),
        ),
        (current, Take(current_arrangement, AudioRevisionRef("first", "audio-one"))),
        (current, Take(current_arrangement, AudioRevisionRef("second", "audio-two"))),
    )


@pytest.mark.parametrize(
    "audio",
    [AudioRevisionRef("first", "audio-two"), AudioRevisionRef("second", "audio-one")],
)
def test_take_lookup_requires_both_take_identity_and_original_audio_revision(
    store: SqliteTakeStore, audio: AudioRevisionRef
) -> None:
    with pytest.raises(KeyError):
        store.load(audio)

    assert store.wav_location(audio) is None


def test_take_lookup_reports_a_missing_arrangement_revision(
    connection: Connection, store: SqliteTakeStore
) -> None:
    connection.execute("PRAGMA foreign_keys = OFF")
    connection.execute("UPDATE registered_takes SET arrangement_revision = 'missing'")

    with pytest.raises(KeyError, match="missing"):
        store.load(AudioRevisionRef("first", "audio-one"))


def test_reconstituting_an_arrangement_checks_scripture_coverage(
    connection: Connection, store: SqliteTakeStore
) -> None:
    connection.execute(
        """
        DELETE FROM arrangement_placements
        WHERE arrangement_id = 'joy' AND arrangement_revision = '2' AND position = 0
        """
    )

    with pytest.raises(ValueError, match="cover the complete song passage"):
        store.load(AudioRevisionRef("first", "audio-one"))
