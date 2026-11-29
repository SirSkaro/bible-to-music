from contextlib import nullcontext
from dataclasses import replace
from sqlite3 import Connection

import pytest

from bible_music.app.take_review.errors import TakeReviewStorageError
from bible_music.domain.arrangement import ArrangementRevision, ExpectedWord
from bible_music.domain.take import AudioRevisionRef
from bible_music.domain.take_review import (
    AuditionWindow,
    EvidenceSource,
    Finding,
    ListenerObservation,
    ObservedWord,
    ReviewOutcome,
    TakeReview,
    TimeSpan,
    TimingPrecision,
)
from bible_music.storage_adapter.sqlite import initialize_schema
from bible_music.storage_adapter.take_reviews import SqliteTakeReviewStore

pytestmark = [pytest.mark.component, pytest.mark.q1]


@pytest.fixture
def store(connection: Connection) -> SqliteTakeReviewStore:
    initialize_schema(connection)
    return SqliteTakeReviewStore(lambda: nullcontext(connection))


@pytest.fixture
def review() -> TakeReview:
    return TakeReview(
        "review",
        ArrangementRevision("arrangement", "edition-1"),
        ListenerObservation(
            AudioRevisionRef("take", "original"),
            "replay listener",
            EvidenceSource.FULL_MIX,
            (
                ObservedWord("sing", TimeSpan(0, 100)),
                ObservedWord("joy", TimeSpan(200, 300)),
                ObservedWord("again", precision=TimingPrecision.APPROXIMATE),
            ),
        ),
        ReviewOutcome.OMISSION,
        (
            Finding(
                ExpectedWord("with", 11, 0),
                AuditionWindow(TimeSpan(0, 300), TimingPrecision.INFERRED),
            ),
        ),
    )


def test_storage_round_trips_reviews_with_and_without_an_audition_window(
    store: SqliteTakeReviewStore, review: TakeReview
) -> None:
    untimed = replace(
        review,
        review_id="other-review",
        observation=replace(review.observation, source=EvidenceSource.ISOLATED_VOCAL),
        findings=(replace(review.findings[0], audition_window=None),),
    )

    assert store.save_if_absent(review) == review
    assert store.save_if_absent(untimed) == untimed
    assert store.find(untimed.review_id) == untimed
    assert store.find(review.review_id) == review


def test_a_second_write_leaves_the_first_assessment_intact(
    store: SqliteTakeReviewStore, review: TakeReview
) -> None:
    store.save_if_absent(review)
    conflicting = replace(
        review, observation=replace(review.observation, listener="second")
    )

    assert store.save_if_absent(conflicting) == review
    assert store.find(review.review_id) == review


def test_a_partial_write_can_be_retried_with_its_original_id(
    connection: Connection, store: SqliteTakeReviewStore, review: TakeReview
) -> None:
    connection.executescript("""
        CREATE TRIGGER refuse_finding BEFORE INSERT ON take_review_findings
        BEGIN SELECT RAISE(ABORT, 'cannot persist finding'); END;
        """)

    with pytest.raises(TakeReviewStorageError, match="Could not save take review"):
        store.save_if_absent(review)

    assert store.find(review.review_id) is None
    connection.execute("DROP TRIGGER refuse_finding")
    assert store.save_if_absent(review) == review
    assert store.find(review.review_id) == review
