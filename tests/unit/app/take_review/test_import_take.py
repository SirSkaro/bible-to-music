from unittest.mock import create_autospec

import pytest

from bible_music.app.take_review.commands import ImportTakeCommand
from bible_music.app.take_review.errors import TakeReviewInputNotFound
from bible_music.app.take_review.get_imported_take import GetImportedTake
from bible_music.app.take_review.import_take import ImportTake
from bible_music.app.take_review.ports.outbound import (
    ImportedTakeLookup,
    ImportedTakeStore,
    TakeImportSource,
    TakeReviewLookup,
)
from bible_music.app.take_review.queries import AssessTakeQuery, GetImportedTakeQuery
from bible_music.app.take_review.views import ImportedTakeView
from bible_music.domain.arrangement import Arrangement
from bible_music.domain.take import AudioRevisionRef, Take

pytestmark = [pytest.mark.unit, pytest.mark.q2]


@pytest.fixture
def arrangement(replayed_take: tuple[TakeReviewLookup, AssessTakeQuery]) -> Arrangement:
    lookup, query = replayed_take
    return lookup.load(query.audio_revision)[1]


def test_import_returns_the_registered_take_and_arrangement(
    arrangement: Arrangement,
) -> None:
    audio_revision = AudioRevisionRef("take-7", "digest")
    source = create_autospec(TakeImportSource, instance=True)
    source.read.return_value = (audio_revision, arrangement, "/audio/take.wav")
    store = create_autospec(ImportedTakeStore, instance=True)

    imported = ImportTake(source, store)(ImportTakeCommand("prepared.json"))

    assert imported == ImportedTakeView("take-7", "digest", "arrangement", "1")
    source.read.assert_called_once_with("prepared.json")
    store.register.assert_called_once_with(
        Take(arrangement.revision, audio_revision), arrangement, "/audio/take.wav"
    )


def test_import_does_not_register_a_take_when_its_audio_cannot_be_verified() -> None:
    source = create_autospec(TakeImportSource, instance=True)
    source.read.side_effect = ValueError("The WAV does not match this audio revision.")
    store = create_autospec(ImportedTakeStore, instance=True)

    with pytest.raises(ValueError, match="does not match"):
        ImportTake(source, store)(ImportTakeCommand("prepared.json"))

    store.register.assert_not_called()


def test_open_returns_the_exact_imported_take(arrangement: Arrangement) -> None:
    take = Take(arrangement.revision, AudioRevisionRef("take-8", "another-digest"))
    lookup = create_autospec(ImportedTakeLookup, instance=True)
    lookup.find_take.return_value = take

    opened = GetImportedTake(lookup)(GetImportedTakeQuery("take-8"))

    assert opened == ImportedTakeView("take-8", "another-digest", "arrangement", "1")
    lookup.find_take.assert_called_once_with("take-8")


def test_open_identifies_the_missing_take() -> None:
    lookup = create_autospec(ImportedTakeLookup, instance=True)
    lookup.find_take.side_effect = KeyError("unknown")

    with pytest.raises(
        TakeReviewInputNotFound, match="Imported take 'unknown' was not found"
    ):
        GetImportedTake(lookup)(GetImportedTakeQuery("unknown"))
