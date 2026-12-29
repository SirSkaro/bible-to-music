"""Persist a take review and its evidence as one immutable SQLite record."""

import json
from collections import defaultdict
from collections.abc import Callable
from contextlib import AbstractContextManager
from datetime import datetime
from sqlite3 import Connection, Error, Row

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

from .sqlite import write_transaction


class SqliteTakeReviewStore:
    def __init__(
        self, connect: Callable[[], AbstractContextManager[Connection]]
    ) -> None:
        self._connect = connect

    def find(self, review_id: str) -> TakeReview | None:
        try:
            with self._connect() as connection:
                return _find_review(connection, review_id)
        except Error as error:
            raise TakeReviewStorageError(
                f"Could not read take review {review_id!r}."
            ) from error

    def list_for_revision(
        self, audio_revision: AudioRevisionRef
    ) -> tuple[tuple[str, str, EvidenceSource, ReviewOutcome, str], ...]:
        try:
            with self._connect() as connection:
                rows = connection.execute(
                    """
                    SELECT review_id, listener, evidence_source, outcome, created_at
                    FROM take_reviews
                    WHERE take_id = ? AND audio_revision = ?
                    ORDER BY created_at DESC, review_id
                    """,
                    (audio_revision.take_id, audio_revision.revision),
                )
                return tuple(
                    (
                        row["review_id"],
                        row["listener"],
                        EvidenceSource[row["evidence_source"]],
                        ReviewOutcome[row["outcome"]],
                        row["created_at"],
                    )
                    for row in rows
                )
        except Error as error:
            raise TakeReviewStorageError(
                f"Could not list reviews for take {audio_revision.take_id!r}."
            ) from error

    def pending_originals(self) -> tuple[AudioRevisionRef, ...]:
        try:
            with self._connect() as connection:
                rows = connection.execute(
                    """SELECT take_id, audio_revision FROM pending_original_reviews
                       ORDER BY position"""
                )
                return tuple(AudioRevisionRef(*row) for row in rows)
        except Error as error:
            raise TakeReviewStorageError(
                "Could not list pending blind reviews."
            ) from error

    def complete_automatic_review(self, review: TakeReview) -> bool:
        """Recheck after inference under the same lock as the evidence write."""
        try:
            with self._connect() as connection, write_transaction(connection):
                pending = connection.execute(
                    """SELECT 1 FROM pending_original_reviews
                       WHERE take_id = ? AND audio_revision = ?
                         AND arrangement_id = ? AND arrangement_revision = ?""",
                    (
                        review.audio_revision.take_id,
                        review.audio_revision.revision,
                        review.arrangement_revision.arrangement_id,
                        review.arrangement_revision.revision,
                    ),
                ).fetchone()
                if pending is None:
                    return False
                _insert_review(connection, review, automatic=True)
                return True
        except Error as error:
            raise TakeReviewStorageError(
                "Could not save automatic blind review."
            ) from error

    def save_if_absent(self, review: TakeReview) -> TakeReview:
        try:
            with self._connect() as connection, write_transaction(connection):
                saved = _find_review(connection, review.review_id)
                if saved is not None:
                    return saved
                _insert_review(connection, review)
        except Error as error:
            raise TakeReviewStorageError(
                f"Could not save take review {review.review_id!r}."
            ) from error
        return review


def _find_review(connection: Connection, review_id: str) -> TakeReview | None:
    parameters = (review_id,)
    review = connection.execute(
        "SELECT * FROM take_reviews WHERE review_id = ?", parameters
    ).fetchone()
    if review is None:
        return None

    words = connection.execute(
        "SELECT * FROM take_review_words WHERE review_id = ? ORDER BY position",
        parameters,
    )
    return TakeReview.reconstitute(
        review_id=review["review_id"],
        arrangement_revision=ArrangementRevision(
            review["arrangement_id"], review["arrangement_revision"]
        ),
        observation=ListenerObservation(
            AudioRevisionRef(review["take_id"], review["audio_revision"]),
            review["listener"],
            EvidenceSource[review["evidence_source"]],
            tuple(_observed_word(word) for word in words),
        ),
        outcome=ReviewOutcome[review["outcome"]],
        findings=_read_findings(connection, review_id),
        created_at=datetime.fromisoformat(review["created_at"]),
    )


def _observed_word(row: Row) -> ObservedWord:
    if row["start_ms"] is None:
        return ObservedWord(row["text"])
    timing = WordTiming(
        row["start_ms"], row["end_ms"], TimingPrecision[row["precision"]]
    )
    return ObservedWord(row["text"], timing)


def _read_findings(connection: Connection, review_id: str) -> tuple[Finding, ...]:
    words_by_finding: defaultdict[int, list[ExpectedWord]] = defaultdict(list)
    words = connection.execute(
        """
        SELECT * FROM take_review_finding_words WHERE review_id = ?
        ORDER BY finding_position, position
        """,
        (review_id,),
    )
    for row in words:
        words_by_finding[row["finding_position"]].append(
            ExpectedWord(row["text"], row["source_word_index"], row["placement_index"])
        )

    observed_by_finding: defaultdict[int, list[int]] = defaultdict(list)
    for row in connection.execute(
        """
        SELECT finding_position, word_position
        FROM take_review_finding_observed_words WHERE review_id = ?
        ORDER BY finding_position, word_position
        """,
        (review_id,),
    ):
        observed_by_finding[row["finding_position"]].append(row["word_position"])

    findings = connection.execute(
        "SELECT * FROM take_review_findings WHERE review_id = ? ORDER BY position",
        (review_id,),
    )
    return tuple(
        _finding(
            row,
            tuple(words_by_finding[row["position"]]),
            tuple(observed_by_finding[row["position"]]),
        )
        for row in findings
    )


def _finding(
    row: Row, words: tuple[ExpectedWord, ...], observed_word_indexes: tuple[int, ...]
) -> Finding:
    timing = _timing(row)
    window = (
        AuditionWindow(timing, TimingPrecision[row["precision"]])
        if timing is not None
        else None
    )
    return Finding(
        words,
        window,
        observed_word_indexes,
        bool(row["unresolved"]),
        voices=tuple(json.loads(row["voices"])),
    )


def _timing(row: Row) -> TimeSpan | None:
    start = row["start_ms"]
    return None if start is None else TimeSpan(start, row["end_ms"])


def _insert_review(
    connection: Connection, review: TakeReview, *, automatic: bool = False
) -> None:
    connection.execute(
        """
        INSERT INTO take_reviews (
            review_id, take_id, audio_revision, arrangement_id, arrangement_revision,
            listener, evidence_source, outcome, created_at, automatic
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            review.review_id,
            review.audio_revision.take_id,
            review.audio_revision.revision,
            review.arrangement_revision.arrangement_id,
            review.arrangement_revision.revision,
            review.observation.listener,
            review.observation.source.name,
            review.outcome.name,
            review.created_at.isoformat(timespec="microseconds"),
            automatic,
        ),
    )
    connection.executemany(
        """
        INSERT INTO take_review_words (review_id, position, text, start_ms, end_ms, precision)
        VALUES (?, ?, ?, ?, ?, ?)
        """,
        (
            (
                review.review_id,
                position,
                word.text,
                *_word_timing_values(word.timing),
            )
            for position, word in enumerate(review.observation.words)
        ),
    )
    _insert_findings(connection, review.review_id, review.findings)


def _insert_findings(
    connection: Connection, review_id: str, findings: tuple[Finding, ...]
) -> None:
    connection.executemany(
        """
        INSERT INTO take_review_findings (
            review_id, position, start_ms, end_ms, precision, unresolved, voices
        ) VALUES (?, ?, ?, ?, ?, ?, ?)
        """,
        (
            (
                review_id,
                position,
                *_window_values(finding.audition_window),
                finding.unresolved,
                json.dumps(finding.voices),
            )
            for position, finding in enumerate(findings)
        ),
    )
    connection.executemany(
        """
        INSERT INTO take_review_finding_words (
            review_id, finding_position, position, text, source_word_index, placement_index
        ) VALUES (?, ?, ?, ?, ?, ?)
        """,
        (
            (
                review_id,
                finding_position,
                position,
                word.text,
                word.source_word_index,
                word.placement_index,
            )
            for finding_position, finding in enumerate(findings)
            for position, word in enumerate(finding.expected_words)
        ),
    )
    connection.executemany(
        """
        INSERT INTO take_review_finding_observed_words (
            review_id, finding_position, word_position
        ) VALUES (?, ?, ?)
        """,
        (
            (review_id, finding_position, word_position)
            for finding_position, finding in enumerate(findings)
            for word_position in finding.observed_word_indexes
        ),
    )


def _word_timing_values(
    timing: WordTiming | None,
) -> tuple[int | None, int | None, str | None]:
    if timing is None:
        return None, None, None
    return timing.start_ms, timing.end_ms, timing.precision.name


def _window_values(
    window: AuditionWindow | None,
) -> tuple[int | None, int | None, str | None]:
    if window is None:
        return (None, None, None)
    return (window.timing.start_ms, window.timing.end_ms, window.precision.name)
