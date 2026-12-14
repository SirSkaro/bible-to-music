"""Persist producer rubrics and their reviews of exact audio revisions."""

from collections.abc import Callable
from contextlib import AbstractContextManager
from datetime import datetime
from sqlite3 import Connection, Error, Row

from bible_music.app.take_review.errors import TakeReviewStorageError
from bible_music.domain.arrangement import ArrangementRevision
from bible_music.domain.rubric_review import ProducerRubric, RubricReview
from bible_music.domain.scripture import SongPassage
from bible_music.domain.take import AudioRevisionRef

from ._song_passage import SONG_PASSAGE_FILTER, song_passage_from_row, song_passage_key
from .sqlite import write_transaction


class SqliteRubricReviewStore:
    def __init__(
        self, connect: Callable[[], AbstractContextManager[Connection]]
    ) -> None:
        self._connect = connect

    def save_review(self, review: RubricReview) -> None:
        try:
            with self._connect() as connection, write_transaction(connection):
                saved = _find_review(connection, review.review_id)
                if saved is not None:
                    if saved != review:
                        raise TakeReviewStorageError(
                            "This rubric review ID already refers to a different review."
                        )
                    return
                _ensure_rubric(connection, review.rubric)
                _insert_review(connection, review)
        except Error as error:
            raise TakeReviewStorageError("Could not save the rubric review.") from error

    def find_review(self, review_id: str) -> RubricReview | None:
        try:
            with self._connect() as connection:
                return _find_review(connection, review_id)
        except Error as error:
            raise TakeReviewStorageError("Could not open the rubric review.") from error

    def list_rubrics(self, song_passage: SongPassage) -> tuple[ProducerRubric, ...]:
        try:
            with self._connect() as connection:
                rows = connection.execute(
                    f"""
                    SELECT DISTINCT rubric_name, rubric_revision, criteria
                    FROM rubric_review_details
                    WHERE {SONG_PASSAGE_FILTER}
                    ORDER BY rubric_name, rubric_revision
                    """,
                    song_passage_key(song_passage),
                )
                return tuple(rubric_from_row(row) for row in rows)
        except Error as error:
            raise TakeReviewStorageError("Could not list producer rubrics.") from error

    def find_rubric(
        self, song_passage: SongPassage, name: str, revision: str
    ) -> ProducerRubric | None:
        try:
            with self._connect() as connection:
                row = connection.execute(
                    f"""
                    SELECT rubric_name, rubric_revision, criteria
                    FROM rubric_review_details
                    WHERE {SONG_PASSAGE_FILTER} AND rubric_name = ? AND rubric_revision = ?
                    LIMIT 1
                    """,
                    (*song_passage_key(song_passage), name, revision),
                ).fetchone()
                return None if row is None else rubric_from_row(row)
        except Error as error:
            raise TakeReviewStorageError(
                "Could not open the producer rubric."
            ) from error

    def current_reviews(
        self, song_passage: SongPassage, rubric: ProducerRubric
    ) -> tuple[RubricReview, ...]:
        try:
            with self._connect() as connection:
                rows = connection.execute(
                    f"""
                    SELECT review.*
                    FROM rubric_review_details AS review
                    JOIN take_registration_order AS take USING (take_id)
                    LEFT JOIN take_audio_repairs AS repair
                      ON repair.take_id = review.take_id
                     AND repair.revision = review.audio_revision
                    WHERE {SONG_PASSAGE_FILTER}
                      AND review.rubric_name = ? AND review.rubric_revision = ?
                      AND review.criteria = ?
                      AND review.position = (
                          SELECT MAX(later.position) FROM rubric_reviews AS later
                          WHERE later.take_id = review.take_id
                            AND later.audio_revision = review.audio_revision
                            AND later.rubric_name = review.rubric_name
                            AND later.rubric_revision = review.rubric_revision
                      )
                    ORDER BY take.position, repair.position
                    """,
                    (
                        *song_passage_key(song_passage),
                        rubric.name,
                        rubric.revision,
                        rubric.criteria,
                    ),
                )
                return tuple(_review(row) for row in rows)
        except Error as error:
            raise TakeReviewStorageError(
                "Could not read the current rubric reviews."
            ) from error


def _ensure_rubric(connection: Connection, rubric: ProducerRubric) -> None:
    connection.execute(
        """
        INSERT INTO producer_rubrics (rubric_name, rubric_revision, criteria)
        VALUES (?, ?, ?) ON CONFLICT (rubric_name, rubric_revision) DO NOTHING
        """,
        (rubric.name, rubric.revision, rubric.criteria),
    )
    (criteria,) = connection.execute(
        "SELECT criteria FROM producer_rubrics WHERE rubric_name = ? AND rubric_revision = ?",
        (rubric.name, rubric.revision),
    ).fetchone()
    if criteria != rubric.criteria:
        raise ValueError("This rubric revision already has different criteria.")


def _insert_review(connection: Connection, review: RubricReview) -> None:
    take_id = review.audio_revision.take_id
    audio_revision = review.audio_revision.revision
    arrangement = review.arrangement_revision
    inserted = connection.execute(
        f"""
        INSERT INTO rubric_reviews (
            review_id, take_id, audio_revision, arrangement_id, arrangement_revision,
            rubric_name, rubric_revision, eligible, score, reason, blind_review_id,
            created_at
        )
        SELECT ?, take.take_id, ?, take.arrangement_id, take.arrangement_revision,
               ?, ?, ?, ?, ?, ?, ?
        FROM registered_takes AS take
        JOIN arrangement_revisions AS arrangement
          ON arrangement.arrangement_id = take.arrangement_id
         AND arrangement.revision = take.arrangement_revision
        WHERE take.take_id = ? AND take.arrangement_id = ? AND take.arrangement_revision = ?
          AND {SONG_PASSAGE_FILTER}
        """,
        (
            review.review_id,
            audio_revision,
            review.rubric.name,
            review.rubric.revision,
            review.eligible,
            review.score,
            review.reason,
            review.blind_review_id,
            review.created_at.isoformat(timespec="microseconds"),
            take_id,
            arrangement.arrangement_id,
            arrangement.revision,
            *song_passage_key(review.song_passage),
        ),
    ).rowcount
    if not inserted:
        raise TakeReviewStorageError(
            "The rubric review needs the take's registered arrangement and song passage."
        )


def _find_review(connection: Connection, review_id: str) -> RubricReview | None:
    row = connection.execute(
        "SELECT * FROM rubric_review_details WHERE review_id = ?", (review_id,)
    ).fetchone()
    return None if row is None else _review(row)


def rubric_from_row(row: Row) -> ProducerRubric:
    return ProducerRubric(row["rubric_name"], row["rubric_revision"], row["criteria"])


def audio_revision_from_row(row: Row) -> AudioRevisionRef:
    return AudioRevisionRef(row["take_id"], row["audio_revision"])


def _review(row: Row) -> RubricReview:
    return RubricReview.reconstitute(
        review_id=row["review_id"],
        song_passage=song_passage_from_row(row),
        audio_revision=audio_revision_from_row(row),
        arrangement_revision=ArrangementRevision(
            row["arrangement_id"], row["arrangement_revision"]
        ),
        rubric=rubric_from_row(row),
        eligible=bool(row["eligible"]),
        score=row["score"],
        reason=row["reason"],
        blind_review_id=row["blind_review_id"],
        created_at=datetime.fromisoformat(row["created_at"]),
    )
