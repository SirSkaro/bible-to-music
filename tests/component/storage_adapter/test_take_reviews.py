from contextlib import nullcontext
from dataclasses import replace
from pathlib import Path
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


def test_storage_reads_a_review_seeded_with_its_recorded_evidence(
    connection: Connection, store: SqliteTakeReviewStore
) -> None:
    seed = Path(__file__).parents[2] / "fixtures/saved_omission_v1.sql"
    connection.executescript(seed.read_text(encoding="utf-8"))
    connection.execute("PRAGMA query_only = ON")

    restored = store.find("review-repeat")

    assert restored is not None
    assert restored.audio_revision == AudioRevisionRef(
        "repeated-chorus",
        "7e050a083c9b5ba155d2826f084f0886ca7f80cb500fcb84aa2cf5b5fc483fc8",
    )
    assert restored.arrangement_revision == ArrangementRevision("repeated-chorus", "1")
    assert restored.outcome == ReviewOutcome.OMISSION
    assert tuple(word.text for word in restored.observation.words) == (
        "we",
        "sing",
        "joy",
        "give",
        "thanks",
        "give",
        "thanks",
    )
    assert restored.findings == (
        Finding(
            ExpectedWord("with", 12, 0),
            AuditionWindow(TimeSpan(220, 1100), TimingPrecision.INFERRED),
        ),
    )


def test_history_lists_only_reviews_of_the_exact_audio_revision(
    connection: Connection, store: SqliteTakeReviewStore
) -> None:
    connection.executescript("""
        INSERT INTO take_reviews VALUES
            ('review-z', 'take', 'original', 'arrangement', '1',
             'vocal listener', 'ISOLATED_VOCAL', 'INCONCLUSIVE'),
            ('different-revision', 'take', 'repaired', 'arrangement', '1',
             'full-mix listener', 'FULL_MIX', 'MATCH'),
            ('different-take', 'other', 'original', 'arrangement', '1',
             'full-mix listener', 'FULL_MIX', 'MATCH'),
            ('review-a', 'take', 'original', 'arrangement', '1',
             'full-mix listener', 'FULL_MIX', 'MATCH');
        PRAGMA query_only = ON;
        """)

    assert store.list_for_revision(AudioRevisionRef("take", "original")) == (
        ("review-a", "full-mix listener", EvidenceSource.FULL_MIX, ReviewOutcome.MATCH),
        (
            "review-z",
            "vocal listener",
            EvidenceSource.ISOLATED_VOCAL,
            ReviewOutcome.INCONCLUSIVE,
        ),
    )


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
