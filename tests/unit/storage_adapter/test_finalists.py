from collections.abc import Callable
from sqlite3 import OperationalError
from unittest.mock import Mock

import pytest

from bible_music.app.take_review.errors import TakeReviewStorageError
from bible_music.domain.rubric_review import ProducerRubric
from bible_music.domain.scripture import (
    PassagePlanRevision,
    ScriptureRange,
    SongPassage,
)
from bible_music.domain.take import AudioRevisionRef
from bible_music.storage_adapter.finalists import SqliteFinalistStore
from bible_music.storage_adapter.rubric_reviews import SqliteRubricReviewStore

pytestmark = [pytest.mark.unit, pytest.mark.q1]

PASSAGE = SongPassage(PassagePlanRevision("plan", "1"), ScriptureRange("edition", 0, 1))
RUBRIC = ProducerRubric("Memorization", "1", "Score clarity of every word.")


@pytest.mark.parametrize(
    ("operation", "message"),
    [
        (lambda store: store.find_review("review"), "Could not open the rubric review"),
        (lambda store: store.save_review(Mock()), "Could not save the rubric review"),
        (lambda store: store.list_rubrics(PASSAGE), "Could not list producer rubrics"),
        (
            lambda store: store.find_rubric(PASSAGE, "Memorization", "1"),
            "Could not open the producer rubric",
        ),
        (
            lambda store: store.current_reviews(PASSAGE, RUBRIC),
            "Could not read the current rubric reviews",
        ),
    ],
)
def test_rubric_review_storage_reports_the_operation_that_failed(
    operation: Callable[[SqliteRubricReviewStore], object], message: str
) -> None:
    failure = OperationalError("workspace unavailable")
    store = SqliteRubricReviewStore(Mock(side_effect=failure))

    with pytest.raises(TakeReviewStorageError, match=message) as error:
        operation(store)

    assert error.value.__cause__ is failure


@pytest.mark.parametrize(
    ("operation", "message"),
    [
        (lambda store: store.find_keeper(PASSAGE), "Could not open the saved keeper"),
        (
            lambda store: store.find_finalist_list(PASSAGE),
            "Could not open the saved finalist list",
        ),
        (
            lambda store: store.save_finalist_list(
                Mock(keeper=AudioRevisionRef("take", "rev"))
            ),
            "Could not save the keeper",
        ),
    ],
)
def test_keeper_storage_explains_which_operation_could_not_open_the_workspace(
    operation: Callable[[SqliteFinalistStore], object], message: str
) -> None:
    failure = OperationalError("workspace unavailable")
    store = SqliteFinalistStore(Mock(side_effect=failure))

    with pytest.raises(TakeReviewStorageError, match=message) as error:
        operation(store)

    assert error.value.__cause__ is failure
