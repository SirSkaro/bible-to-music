from hashlib import sha256
from sqlite3 import OperationalError
from unittest.mock import Mock

import pytest

from bible_music.app.take_review.errors import TakeReviewStorageError
from bible_music.domain.arrangement import ArrangementRevision
from bible_music.domain.scripture import (
    PassagePlanRevision,
    ScriptureRange,
    SongPassage,
)
from bible_music.domain.take import AudioRevision, AudioRevisionRef, Repair, Take
from bible_music.storage_adapter.audio_codec import AudioCodec, AudioCodecError
from bible_music.storage_adapter.takes import SqliteTakeStore

pytestmark = [pytest.mark.unit, pytest.mark.q1]


@pytest.mark.parametrize(
    ("operation", "arguments", "message"),
    [
        ("find_take_with_arrangement", ("take",), "Could not read take 'take'"),
        ("generation_for_take", ("take",), "Could not read the generation request"),
        ("list_registered_takes", (), "Could not list registered takes"),
        (
            "list_take_ids_for_song_passage",
            (
                SongPassage(
                    PassagePlanRevision("plan", "1"), ScriptureRange("studio", 0, 2)
                ),
            ),
            "Could not list takes for the song passage",
        ),
        ("load", (AudioRevisionRef("take", "audio"),), "Could not load take 'take'"),
        (
            "read_audio",
            (AudioRevisionRef("take", "audio"),),
            "Could not read the WAV for take 'take'",
        ),
    ],
)
def test_unavailable_database_is_reported_as_a_take_read_failure(
    operation: str, arguments: tuple[object, ...], message: str
) -> None:
    failure = OperationalError("database unavailable")
    store = SqliteTakeStore(Mock(side_effect=failure), Mock(spec=AudioCodec))

    with pytest.raises(TakeReviewStorageError, match=message) as error:
        getattr(store, operation)(*arguments)

    assert error.value.__cause__ is failure


@pytest.mark.parametrize(
    ("digest", "message"),
    [
        ("0" * 64, "The supplied WAV does not match"),
        ("f" * 64, "The supplied WAV does not match"),
        (sha256(b"not a WAV").hexdigest(), "Could not encode and verify the WAV"),
    ],
)
def test_registration_rejects_unverifiable_input_before_opening_a_transaction(
    digest: str, message: str
) -> None:
    codec = Mock(spec=AudioCodec)
    codec.encode.side_effect = AudioCodecError("Invalid WAV")
    store = SqliteTakeStore(
        Mock(side_effect=AssertionError("Unexpected database access")), codec
    )
    take = Take.create(ArrangementRevision("arrangement", "1"), digest)

    with pytest.raises(TakeReviewStorageError, match=message):
        store.register_take(take, b"not a WAV")


@pytest.mark.parametrize("restored", [b"different", b"Different"])
def test_registration_rejects_an_inexact_codec_round_trip(restored: bytes) -> None:
    wav = b"RIFF\x00\x00\x00\x00WAVE"
    take = Take.create(ArrangementRevision("arrangement", "1"), sha256(wav).hexdigest())
    codec = Mock(spec=AudioCodec)
    codec.encode.return_value = b"encoded"
    codec.decode.return_value = restored
    store = SqliteTakeStore(
        Mock(side_effect=AssertionError("Unexpected database access")), codec
    )

    with pytest.raises(TakeReviewStorageError, match="The restored WAV differs"):
        store.register_take(take, wav)


@pytest.mark.parametrize("parent_take", ["a-take", "z-take"])
def test_repair_cannot_inherit_from_another_take(parent_take: str) -> None:
    wav = b"RIFF\x00\x00\x00\x00WAVE"
    repair = AudioRevision(
        AudioRevisionRef("this-take", "repair"),
        sha256(wav).hexdigest(),
        Repair(AudioRevisionRef(parent_take, "original"), 1_000),
    )
    store = SqliteTakeStore(
        Mock(side_effect=AssertionError("Unexpected database access")),
        Mock(spec=AudioCodec),
    )

    with pytest.raises(TakeReviewStorageError, match="a parent from the same take"):
        store.record_repair(repair, wav)
