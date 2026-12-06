from sqlite3 import OperationalError
from unittest.mock import Mock

import pytest

from bible_music.app.take_review.errors import TakeReviewStorageError
from bible_music.domain.arrangement import ArrangementRevision
from bible_music.domain.take import AudioRevisionRef, Take
from bible_music.storage_adapter.takes import SqliteTakeStore

pytestmark = [pytest.mark.unit, pytest.mark.q1]


@pytest.mark.parametrize(
    ("operation", "arguments", "message"),
    [
        ("find_take", ("take",), "Could not read take 'take'"),
        ("load", (AudioRevisionRef("take", "audio"),), "Could not load take 'take'"),
        (
            "wav_location",
            (AudioRevisionRef("take", "audio"),),
            "Could not locate the WAV for take 'take'",
        ),
    ],
)
def test_unavailable_database_is_reported_as_a_take_read_failure(
    operation: str, arguments: tuple[object, ...], message: str
) -> None:
    failure = OperationalError("database unavailable")
    store = SqliteTakeStore(Mock(side_effect=failure))

    with pytest.raises(TakeReviewStorageError, match=message) as error:
        getattr(store, operation)(*arguments)

    assert error.value.__cause__ is failure


def test_unavailable_database_is_reported_as_a_take_registration_failure() -> None:
    failure = OperationalError("database unavailable")
    store = SqliteTakeStore(Mock(side_effect=failure))
    revision = ArrangementRevision("arrangement", "2")
    take = Take(revision, AudioRevisionRef("take", "audio"))
    arrangement = Mock(spec_set=("revision",), revision=revision)

    with pytest.raises(
        TakeReviewStorageError, match="Could not register take 'take'"
    ) as error:
        store.register(take, arrangement, "/recordings/take.wav")

    assert error.value.__cause__ is failure
