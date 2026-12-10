from contextlib import nullcontext
from dataclasses import replace
from hashlib import sha256
from importlib.resources import files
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
from bible_music.storage_adapter.sqlite import (
    initialize_schema,
    migrate,
    write_transaction,
)
from bible_music.storage_adapter.take_reviews import SqliteTakeReviewStore
from bible_music.storage_adapter.takes import SqliteTakeStore
from bible_music.storage_adapter.wavpack import WavPackCodec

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
                (ExpectedWord("with", 11, 0), ExpectedWord("great", 12, 0)),
                AuditionWindow(TimeSpan(0, 300), TimingPrecision.INFERRED),
            ),
            Finding((ExpectedWord("today", 15, 1),), None),
        ),
    )


def test_storage_round_trips_ordered_omissions_with_and_without_an_audition_window(
    store: SqliteTakeReviewStore, review: TakeReview
) -> None:
    untimed = replace(
        review,
        review_id="other-review",
        observation=replace(review.observation, source=EvidenceSource.ISOLATED_VOCAL),
        findings=(review.findings[1],),
    )

    assert store.save_if_absent(review) == review
    assert store.save_if_absent(untimed) == untimed
    assert store.find(untimed.review_id) == untimed
    assert store.find(review.review_id) == review


def test_a_saved_review_and_its_wav_reopen_after_the_workspace_is_upgraded(
    connection: Connection,
) -> None:
    migrations = files("bible_music.storage_adapter").joinpath("migrations")
    migrate(
        connection,
        tuple(
            migrations.joinpath(name).read_text(encoding="utf-8")
            for name in (
                "0001_create_take_reviews.sql",
                "0002_register_takes.sql",
                "0003_store_audio_revisions.sql",
                "0004_store_wavpack.sql",
                "0005_store_opaque_audio_payloads.sql",
            )
        ),
    )
    fixtures = Path(__file__).parents[2] / "fixtures"
    seed = fixtures / "saved_omission_v1.sql"
    connection.executescript(seed.read_text(encoding="utf-8"))
    arrangements = fixtures / "registered_chorus_arrangements.sql"
    connection.executescript(arrangements.read_text(encoding="utf-8"))
    wav = (fixtures / "replays/repeated-chorus/take.wav").read_bytes()
    codec = WavPackCodec()
    with write_transaction(connection):
        connection.execute("""
            INSERT INTO registered_takes VALUES
                ('repeated-chorus', 'original', 'repeated-chorus', '1')
            """)
        connection.execute(
            "INSERT INTO take_audio_revisions VALUES ('repeated-chorus', 'original', ?, ?)",
            (sha256(wav).hexdigest(), codec.encode(wav)),
        )
    initialize_schema(connection)
    connection.execute("PRAGMA query_only = ON")
    store = SqliteTakeReviewStore(lambda: nullcontext(connection))
    takes = SqliteTakeStore(lambda: nullcontext(connection), codec)

    restored = store.find("review-repeat")

    assert restored is not None
    assert restored.audio_revision == AudioRevisionRef("repeated-chorus", "original")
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
            (ExpectedWord("with", 12, 0),),
            AuditionWindow(TimeSpan(220, 1100), TimingPrecision.INFERRED),
        ),
    )
    assert takes.read_audio(restored.audio_revision) == wav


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
        CREATE TRIGGER refuse_finding BEFORE INSERT ON take_review_finding_words
        WHEN NEW.finding_position = 1
        BEGIN SELECT RAISE(ABORT, 'cannot persist omission word'); END;
        """)

    with pytest.raises(TakeReviewStorageError, match="Could not save take review"):
        store.save_if_absent(review)

    assert store.find(review.review_id) is None
    connection.execute("DROP TRIGGER refuse_finding")
    assert store.save_if_absent(review) == review
    assert store.find(review.review_id) == review
