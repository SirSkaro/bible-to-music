"""Persist rubric reviews and the finalist list that a producer chose from."""

from collections.abc import Callable
from contextlib import AbstractContextManager
from datetime import datetime
from sqlite3 import Connection, Error, Row

from bible_music.app.take_review.errors import TakeReviewStorageError
from bible_music.domain.arrangement import ArrangementRevision
from bible_music.domain.finalist_list import FinalistList
from bible_music.domain.rubric_review import ProducerRubric, RubricReview
from bible_music.domain.scripture import (
    PassagePlanRevision,
    ScriptureRange,
    SongPassage,
)
from bible_music.domain.take import AudioRevisionRef

from .sqlite import write_transaction

_PASSAGE_FILTER = """
    plan_id = ? AND plan_revision = ? AND edition = ?
    AND source_start = ? AND source_stop = ?
"""
_SAVED_LIST = """
    SELECT saved.list_id, finalist.review_id = saved.keeper_review_id AS chosen, review.*
    FROM saved_finalist_lists AS saved
    JOIN saved_finalists AS finalist USING (list_id)
    JOIN rubric_review_details AS review USING (review_id)
"""


class SqliteFinalistStore:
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
                    WHERE {_PASSAGE_FILTER}
                    ORDER BY rubric_name, rubric_revision
                    """,
                    _passage_key(song_passage),
                )
                return tuple(_rubric(row) for row in rows)
        except Error as error:
            raise TakeReviewStorageError("Could not list producer rubrics.") from error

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
                    WHERE {_PASSAGE_FILTER}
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
                        *_passage_key(song_passage),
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

    def save_keeper(self, finalists: FinalistList) -> None:
        if finalists.keeper is None:
            raise ValueError("Choose a keeper before saving the finalist list.")
        try:
            with self._connect() as connection, write_transaction(connection):
                _insert_finalists(connection, finalists)
                rows = connection.execute(
                    f"""
                    {_SAVED_LIST}
                    WHERE saved.list_id = ?
                    ORDER BY finalist.position
                    """,
                    (finalists.list_id,),
                ).fetchall()
                if _finalist_list(rows) != finalists:
                    raise TakeReviewStorageError(
                        "The keeper must match the recorded finalist list and reviews."
                    )
        except Error as error:
            raise TakeReviewStorageError("Could not save the keeper.") from error

    def find_keeper(self, song_passage: SongPassage) -> FinalistList | None:
        try:
            with self._connect() as connection:
                rows = connection.execute(
                    f"""
                    {_SAVED_LIST}
                    WHERE saved.list_id = (
                        SELECT list_id FROM saved_finalist_lists
                        WHERE {_PASSAGE_FILTER}
                        ORDER BY position DESC LIMIT 1
                    )
                    ORDER BY finalist.position
                    """,
                    _passage_key(song_passage),
                ).fetchall()
                return _finalist_list(rows)
        except Error as error:
            raise TakeReviewStorageError("Could not open the saved keeper.") from error


def _insert_finalists(connection: Connection, finalists: FinalistList) -> None:
    keeper_review_id = next(
        review.review_id
        for review in finalists.finalists
        if review.audio_revision == finalists.keeper
    )
    inserted = connection.execute(
        """
        INSERT INTO saved_finalist_lists (
            list_id, plan_id, plan_revision, edition, source_start, source_stop,
            rubric_name, rubric_revision, keeper_review_id
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
        ON CONFLICT (list_id) DO NOTHING
        """,
        (
            finalists.list_id,
            *_passage_key(finalists.song_passage),
            finalists.rubric.name,
            finalists.rubric.revision,
            keeper_review_id,
        ),
    ).rowcount
    if inserted:
        connection.executemany(
            "INSERT INTO saved_finalists (list_id, position, review_id) VALUES (?, ?, ?)",
            (
                (finalists.list_id, position, review.review_id)
                for position, review in enumerate(finalists.finalists)
            ),
        )


def _finalist_list(rows: list[Row]) -> FinalistList | None:
    if not rows:
        return None
    chosen = next(row for row in rows if row["chosen"])
    return FinalistList.reconstitute(
        list_id=chosen["list_id"],
        song_passage=_song_passage(chosen),
        rubric=_rubric(chosen),
        finalists=tuple(_review(row) for row in rows),
        keeper=_audio_revision(chosen),
    )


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
          AND {_PASSAGE_FILTER}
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
            *_passage_key(review.song_passage),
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


def _passage_key(song_passage: SongPassage) -> tuple[str, str, str, int, int]:
    plan = song_passage.plan_revision
    scripture = song_passage.scripture
    return (
        plan.plan_id,
        plan.revision,
        scripture.edition,
        scripture.start,
        scripture.stop,
    )


def _song_passage(row: Row) -> SongPassage:
    return SongPassage(
        PassagePlanRevision(row["plan_id"], row["plan_revision"]),
        ScriptureRange(row["edition"], row["source_start"], row["source_stop"]),
    )


def _rubric(row: Row) -> ProducerRubric:
    return ProducerRubric(row["rubric_name"], row["rubric_revision"], row["criteria"])


def _audio_revision(row: Row) -> AudioRevisionRef:
    return AudioRevisionRef(row["take_id"], row["audio_revision"])


def _review(row: Row) -> RubricReview:
    return RubricReview.reconstitute(
        review_id=row["review_id"],
        song_passage=_song_passage(row),
        audio_revision=_audio_revision(row),
        arrangement_revision=ArrangementRevision(
            row["arrangement_id"], row["arrangement_revision"]
        ),
        rubric=_rubric(row),
        eligible=bool(row["eligible"]),
        score=row["score"],
        reason=row["reason"],
        blind_review_id=row["blind_review_id"],
        created_at=datetime.fromisoformat(row["created_at"]),
    )
