from sqlite3 import OperationalError
from unittest.mock import Mock

import pytest

from bible_music.app.take_review.errors import TakeReviewStorageError
from bible_music.domain.take import AudioRevisionRef
from bible_music.storage_adapter.takes import SqliteTakeStore

pytestmark = [pytest.mark.unit, pytest.mark.q1]


@pytest.mark.parametrize(
    ("operation", "arguments", "message"),
    [
        ("find_take_with_arrangement", ("take",), "Could not read take 'take'"),
        ("list_registered_takes", (), "Could not list registered takes"),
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
