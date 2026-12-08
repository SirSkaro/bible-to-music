from sqlite3 import OperationalError
from unittest.mock import Mock

import pytest

from bible_music.app.take_review.errors import TakeReviewStorageError
from bible_music.domain.take import AudioRevisionRef
from bible_music.storage_adapter.take_reviews import SqliteTakeReviewStore

pytestmark = [pytest.mark.unit, pytest.mark.q1]


def test_unavailable_connection_is_reported_as_a_read_failure() -> None:
    failure = OperationalError("database unavailable")
    store = SqliteTakeReviewStore(Mock(side_effect=failure))

    with pytest.raises(
        TakeReviewStorageError, match="Could not read take review 'review'"
    ) as error:
        store.find("review")

    assert error.value.__cause__ is failure


def test_unavailable_connection_is_reported_as_a_write_failure() -> None:
    failure = OperationalError("database unavailable")
    store = SqliteTakeReviewStore(Mock(side_effect=failure))
    review = Mock(spec_set=("review_id",), review_id="review")

    with pytest.raises(
        TakeReviewStorageError, match="Could not save take review 'review'"
    ) as error:
        store.save_if_absent(review)

    assert error.value.__cause__ is failure


def test_unavailable_connection_is_reported_as_a_history_failure() -> None:
    failure = OperationalError("database unavailable")
    store = SqliteTakeReviewStore(Mock(side_effect=failure))

    with pytest.raises(
        TakeReviewStorageError, match="Could not list reviews for take 'take'"
    ) as error:
        store.list_for_revision(AudioRevisionRef("take", "original"))

    assert error.value.__cause__ is failure
