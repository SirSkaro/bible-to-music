from contextlib import nullcontext
from dataclasses import replace
from sqlite3 import Connection

import pytest

from bible_music.domain.arrangement import (
    Arrangement,
    ArrangementRevision,
    LyricPlacement,
)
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
def arrangement() -> Arrangement:
    edition = "synthetic-1"
    chorus = ScriptureRange(edition, 7, 8)
    return Arrangement(
        ArrangementRevision("joy", "2"),
        SongPassage(PassagePlanRevision("source", "3"), ScriptureRange(edition, 5, 8)),
        ("sing", "with", "joy"),
        (
            LyricPlacement("verse", "lead", ScriptureRange(edition, 5, 7)),
            LyricPlacement("chorus", "lead", chorus),
            LyricPlacement("chorus", "harmony", chorus, repeat=True),
        ),
    )


@pytest.fixture
def store(connection: Connection) -> SqliteTakeStore:
    initialize_schema(connection)
    return SqliteTakeStore(lambda: nullcontext(connection))


def test_registered_take_reopens_with_its_exact_arrangement_and_wav_location(
    connection: Connection, store: SqliteTakeStore, arrangement: Arrangement
) -> None:
    take = Take(arrangement.revision, AudioRevisionRef("first", "audio-one"))
    store.register(take, arrangement, "/recordings/original.wav")

    reopened = SqliteTakeStore(lambda: nullcontext(connection))
    assert reopened.find_take("first") == take
    assert reopened.load(AudioRevisionRef("first", "audio-one")) == (take, arrangement)
    assert reopened.wav_location(take.original_audio) == "/recordings/original.wav"


def test_importing_different_audio_under_the_same_take_leaves_the_original_intact(
    store: SqliteTakeStore, arrangement: Arrangement
) -> None:
    first = Take(arrangement.revision, AudioRevisionRef("take", "audio-one"))
    different = replace(first, original_audio=AudioRevisionRef("take", "audio-two"))
    store.register(first, arrangement, "/recordings/first.wav")

    with pytest.raises(ValueError, match="Take 'take'"):
        store.register(different, arrangement, "/recordings/second.wav")

    assert store.find_take("take") == first
    assert store.wav_location(first.original_audio) == "/recordings/first.wav"


def test_shared_arrangement_revision_cannot_be_reused_with_different_words(
    store: SqliteTakeStore, arrangement: Arrangement
) -> None:
    first = Take(arrangement.revision, AudioRevisionRef("first", "audio-one"))
    second = Take(arrangement.revision, AudioRevisionRef("second", "audio-two"))
    store.register(first, arrangement, "/recordings/first.wav")
    conflicting = replace(arrangement, scripture_words=("sing", "for", "joy"))

    with pytest.raises(ValueError, match=r"Arrangement .* revision"):
        store.register(second, conflicting, "/recordings/second.wav")

    assert store.load(first.original_audio) == (first, arrangement)
    with pytest.raises(KeyError, match="second"):
        store.find_take("second")


def test_reimporting_the_same_take_updates_its_wav_location(
    store: SqliteTakeStore, arrangement: Arrangement
) -> None:
    take = Take(arrangement.revision, AudioRevisionRef("take", "audio-one"))
    store.register(take, arrangement, "/recordings/old.wav")

    imported_again = replace(arrangement, revision=replace(arrangement.revision))
    store.register(take, imported_again, "/recordings/moved.wav")

    assert store.load(take.original_audio) == (take, arrangement)
    assert store.wav_location(take.original_audio) == "/recordings/moved.wav"


def test_take_lookup_requires_both_take_identity_and_original_audio_revision(
    store: SqliteTakeStore, arrangement: Arrangement
) -> None:
    take = Take(arrangement.revision, AudioRevisionRef("first", "audio-one"))
    store.register(take, arrangement, "/recordings/first.wav")

    for revision in (
        AudioRevisionRef("first", "audio-two"),
        AudioRevisionRef("second", "audio-one"),
    ):
        with pytest.raises(KeyError):
            store.load(revision)
        assert store.wav_location(revision) is None


def test_a_take_can_only_register_the_arrangement_revision_it_references(
    store: SqliteTakeStore, arrangement: Arrangement
) -> None:
    take = Take(ArrangementRevision("joy", "other"), AudioRevisionRef("first", "one"))

    with pytest.raises(
        ValueError, match="does not reference this arrangement revision"
    ):
        store.register(take, arrangement, "/recordings/first.wav")


def test_failed_registration_does_not_claim_the_new_arrangement_revision(
    store: SqliteTakeStore, arrangement: Arrangement
) -> None:
    audio = AudioRevisionRef("first", "audio-one")
    first = Take(arrangement.revision, audio)
    store.register(first, arrangement, "/recordings/first.wav")
    next_revision = replace(arrangement, revision=ArrangementRevision("joy", "3"))

    with pytest.raises(ValueError, match="Take 'first'"):
        store.register(
            Take(next_revision.revision, audio), next_revision, "/recordings/first.wav"
        )

    different = replace(next_revision, scripture_words=("sing", "for", "joy"))
    second = Take(different.revision, AudioRevisionRef("second", "audio-one"))
    store.register(second, different, "/recordings/second.wav")
    assert store.load(second.original_audio) == (second, different)
    assert store.load(first.original_audio) == (first, arrangement)
