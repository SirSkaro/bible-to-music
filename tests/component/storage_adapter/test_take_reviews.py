from contextlib import nullcontext
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from hashlib import sha256
from importlib.resources import files
from pathlib import Path
from sqlite3 import Connection, IntegrityError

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
    WordTiming,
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
def migrations_through_review_dates() -> tuple[str, ...]:
    directory = files("bible_music.storage_adapter").joinpath("migrations")
    return tuple(
        migration.read_text(encoding="utf-8")
        for migration in sorted(directory.iterdir(), key=lambda entry: entry.name)
        if migration.name.endswith(".sql") and migration.name[:4] <= "0009"
    )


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
                ObservedWord("sing", WordTiming(0, 100)),
                ObservedWord("joy", WordTiming(200, 300)),
                ObservedWord("again"),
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
        created_at=datetime(2026, 12, 10, 15, 30, tzinfo=UTC),
    )


def test_storage_round_trips_ordered_omissions_with_and_without_an_audition_window(
    store: SqliteTakeReviewStore, review: TakeReview
) -> None:
    untimed = replace(
        review,
        review_id="other-review",
        observation=replace(review.observation, source=EvidenceSource.ISOLATED_VOCAL),
        findings=(review.findings[1],),
        created_at=datetime(2026, 12, 9, 15, 30, tzinfo=UTC),
    )

    assert store.save_if_absent(review) == review
    assert store.save_if_absent(untimed) == untimed
    assert store.find(untimed.review_id) == untimed
    assert store.find(review.review_id) == review
    assert store.list_for_revision(review.audio_revision) == (
        (
            "review",
            "replay listener",
            EvidenceSource.FULL_MIX,
            ReviewOutcome.OMISSION,
            "2026-12-10T15:30:00.000000+00:00",
        ),
        (
            "other-review",
            "replay listener",
            EvidenceSource.ISOLATED_VOCAL,
            ReviewOutcome.OMISSION,
            "2026-12-09T15:30:00.000000+00:00",
        ),
    )


@pytest.mark.parametrize(
    ("position", "precision"),
    [
        pytest.param(0, None, id="bounds-without-precision"),
        pytest.param(2, "PRECISE", id="precision-without-bounds"),
    ],
)
def test_workspace_keeps_word_bounds_and_precision_together(
    connection: Connection,
    store: SqliteTakeReviewStore,
    review: TakeReview,
    position: int,
    precision: str | None,
) -> None:
    store.save_if_absent(review)
    with pytest.raises(IntegrityError):
        connection.execute(
            "UPDATE take_review_words SET precision = ? WHERE review_id = ? AND position = ?",
            (precision, review.review_id, position),
        )


def test_saved_exact_and_unresolved_lyric_findings_reopen_after_a_schema_upgrade(
    connection: Connection, migrations_through_review_dates: tuple[str, ...]
) -> None:
    migrate(connection, migrations_through_review_dates)
    connection.executescript("""
        INSERT INTO take_reviews (
            review_id, take_id, audio_revision, arrangement_id, arrangement_revision,
            listener, evidence_source, outcome, created_at
        ) VALUES (
            'differences', 'take', 'original', 'arrangement', '1',
            'replay listener', 'FULL_MIX', 'INCONCLUSIVE', '2026-12-09T15:30:00.222333+00:00'
        );
        INSERT INTO take_review_words VALUES
            ('differences', 0, 'sing', 0, 100, 'PRECISE'),
            ('differences', 1, 'loudly', 110, 230, 'APPROXIMATE'),
            ('differences', 2, 'now', 250, 330, 'APPROXIMATE'),
            ('differences', 3, 'sing', 400, 500, 'PRECISE'),
            ('differences', 4, 'once', NULL, NULL, NULL),
            ('differences', 5, 'more', NULL, NULL, NULL);
        INSERT INTO take_review_findings (
            review_id, position, start_ms, end_ms, precision, unresolved
        ) VALUES
            ('differences', 2, NULL, NULL, NULL, 0),
            ('differences', 0, 110, 230, 'APPROXIMATE', 0),
            ('differences', 1, NULL, NULL, NULL, 1);
        INSERT INTO take_review_finding_words VALUES
            ('differences', 0, 0, 'softly', 11, 0),
            ('differences', 1, 0, 'sing', 12, 0),
            ('differences', 1, 1, 'sing', 13, 0);
        INSERT INTO take_review_finding_observed_words VALUES
            ('differences', 2, 5),
            ('differences', 0, 1),
            ('differences', 1, 2),
            ('differences', 1, 3),
            ('differences', 2, 4);
        """)
    initialize_schema(connection)
    assert connection.execute("PRAGMA foreign_key_check").fetchall() == []
    connection.execute("PRAGMA query_only = ON")
    store = SqliteTakeReviewStore(lambda: nullcontext(connection))

    restored = store.find("differences")

    assert restored is not None
    assert restored.audio_revision == AudioRevisionRef("take", "original")
    assert restored.arrangement_revision == ArrangementRevision("arrangement", "1")
    assert restored.observation.words[-2:] == (
        ObservedWord("once"),
        ObservedWord("more"),
    )
    assert restored.outcome is ReviewOutcome.INCONCLUSIVE
    assert restored.created_at == datetime(2026, 12, 9, 15, 30, 0, 222333, tzinfo=UTC)
    assert restored.findings == (
        Finding(
            (ExpectedWord("softly", 11, 0),),
            AuditionWindow(TimeSpan(110, 230), TimingPrecision.APPROXIMATE),
            (1,),
        ),
        Finding(
            (ExpectedWord("sing", 12, 0), ExpectedWord("sing", 13, 0)),
            None,
            (2, 3),
            unresolved=True,
        ),
        Finding((), None, (4, 5)),
    )


def test_storage_saves_heard_word_references_and_voices_for_each_finding(
    store: SqliteTakeReviewStore, review: TakeReview
) -> None:
    differences = replace(
        review,
        review_id="differences",
        outcome=ReviewOutcome.INCONCLUSIVE,
        findings=(
            Finding((ExpectedWord("softly", 10, 0),), None, (0,)),
            Finding(
                (),
                AuditionWindow(TimeSpan(200, 300), TimingPrecision.PRECISE),
                (1,),
                voices=("backing",),
            ),
            Finding(
                (ExpectedWord("today", 15, 1),),
                None,
                (2,),
                unresolved=True,
                voices=("lead", "backing"),
            ),
        ),
    )

    store.save_if_absent(review)
    store.save_if_absent(differences)

    assert store.find(differences.review_id) == differences
    assert store.find(review.review_id) == review


def test_a_saved_review_and_its_wav_reopen_after_the_workspace_is_upgraded(
    connection: Connection, migrations_through_review_dates: tuple[str, ...]
) -> None:
    migrate(connection, migrations_through_review_dates[:5])
    fixtures = Path(__file__).parents[2] / "fixtures"
    seed = fixtures / "saved_omission_v1.sql"
    connection.executescript(seed.read_text(encoding="utf-8"))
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
    migrate(connection, migrations_through_review_dates)
    with pytest.raises(IntegrityError, match="reviews without creation dates"):
        initialize_schema(connection)
    assert tuple(connection.execute("PRAGMA user_version").fetchone()) == (9,)
    assert tuple(
        connection.execute("SELECT created_at FROM take_reviews").fetchone()
    ) == (None,)

    connection.execute("""
        UPDATE take_reviews SET created_at = '2026-12-09T15:30:00.000000+00:00'
        WHERE review_id = 'review-repeat'
        """)
    initialize_schema(connection)
    connection.execute("PRAGMA query_only = ON")
    store = SqliteTakeReviewStore(lambda: nullcontext(connection))
    takes = SqliteTakeStore(lambda: nullcontext(connection), codec)

    restored = store.find("review-repeat")

    assert restored is not None
    assert restored.audio_revision == AudioRevisionRef("repeated-chorus", "original")
    assert restored.arrangement_revision == ArrangementRevision("repeated-chorus", "1")
    assert restored.outcome == ReviewOutcome.OMISSION
    assert restored.created_at == datetime(2026, 12, 9, 15, 30, tzinfo=UTC)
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
    assert restored.findings[0].unresolved is False
    assert takes.read_audio(restored.audio_revision) == wav
    take, arrangement = takes.load(restored.audio_revision)
    assert take.original_audio.ref == restored.audio_revision
    assert take.revisions == (take.original_audio,)
    assert arrangement.revision == restored.arrangement_revision


def test_history_lists_the_exact_audio_revision_newest_first(
    connection: Connection, store: SqliteTakeReviewStore
) -> None:
    connection.executescript("""
        INSERT INTO take_reviews (
            review_id, take_id, audio_revision, arrangement_id, arrangement_revision,
            listener, evidence_source, outcome, created_at
        ) VALUES
            ('review-z', 'take', 'original', 'arrangement', '1',
             'vocal listener', 'ISOLATED_VOCAL', 'INCONCLUSIVE', '2026-12-10T19:30:00.000001+00:00'),
            ('different-revision', 'take', 'repaired', 'arrangement', '1',
             'full-mix listener', 'FULL_MIX', 'MATCH', '2026-12-11T19:30:00.000000+00:00'),
            ('different-take', 'other', 'original', 'arrangement', '1',
             'full-mix listener', 'FULL_MIX', 'MATCH', '2026-12-11T19:30:00.000000+00:00'),
            ('review-a', 'take', 'original', 'arrangement', '1',
             'full-mix listener', 'FULL_MIX', 'MATCH', '2026-12-10T19:30:00.000000+00:00'),
            ('review-b', 'take', 'original', 'arrangement', '1',
             'full-mix listener', 'FULL_MIX', 'MATCH', '2026-12-10T19:30:00.000001+00:00');
        PRAGMA query_only = ON;
        """)

    assert store.list_for_revision(AudioRevisionRef("take", "original")) == (
        (
            "review-b",
            "full-mix listener",
            EvidenceSource.FULL_MIX,
            ReviewOutcome.MATCH,
            "2026-12-10T19:30:00.000001+00:00",
        ),
        (
            "review-z",
            "vocal listener",
            EvidenceSource.ISOLATED_VOCAL,
            ReviewOutcome.INCONCLUSIVE,
            "2026-12-10T19:30:00.000001+00:00",
        ),
        (
            "review-a",
            "full-mix listener",
            EvidenceSource.FULL_MIX,
            ReviewOutcome.MATCH,
            "2026-12-10T19:30:00.000000+00:00",
        ),
    )


def test_a_second_write_leaves_the_first_assessment_intact(
    store: SqliteTakeReviewStore, review: TakeReview
) -> None:
    store.save_if_absent(review)
    conflicting = replace(
        review,
        observation=replace(review.observation, listener="second"),
        created_at=review.created_at + timedelta(seconds=1),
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


def test_custom_refrain_finding_preserves_its_placement_without_a_scripture_position(
    store: SqliteTakeReviewStore, review: TakeReview
) -> None:
    refrain = replace(
        review, findings=(Finding((ExpectedWord("hallelujah", None, 2),), None),)
    )
    store.save_if_absent(refrain)
    assert store.find(refrain.review_id) == refrain
