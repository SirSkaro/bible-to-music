"""Persist the finalist list the producer chose a keeper from."""

from collections.abc import Callable
from contextlib import AbstractContextManager
from sqlite3 import Connection, Error, Row

from bible_music.app.take_review.errors import TakeReviewStorageError
from bible_music.domain.finalist_list import FinalistEntry, FinalistList
from bible_music.domain.scripture import SongPassage
from bible_music.domain.take import AudioRevisionRef

from ._song_passage import SONG_PASSAGE_FILTER, song_passage_from_row, song_passage_key
from .rubric_reviews import audio_revision_from_row, rubric_from_row
from .sqlite import write_transaction

_SAVED_LIST = """
    SELECT saved.list_id, finalist.review_id = saved.keeper_review_id AS chosen,
           review.review_id, review.take_id, review.audio_revision, review.score,
           review.reason, review.rubric_name, review.rubric_revision, review.criteria,
           review.plan_id, review.plan_revision, review.edition,
           review.source_start, review.source_stop
    FROM saved_finalist_lists AS saved
    JOIN saved_finalists AS finalist USING (list_id)
    JOIN rubric_review_details AS review USING (review_id)
"""
_LATEST_LIST_ID = f"""
    SELECT list_id FROM saved_finalist_lists
    WHERE {SONG_PASSAGE_FILTER}
    ORDER BY position DESC LIMIT 1
"""


class SqliteFinalistStore:
    def __init__(
        self, connect: Callable[[], AbstractContextManager[Connection]]
    ) -> None:
        self._connect = connect

    def save_finalist_list(self, finalists: FinalistList) -> None:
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

    def find_finalist_list(self, song_passage: SongPassage) -> FinalistList | None:
        try:
            with self._connect() as connection:
                rows = connection.execute(
                    f"""
                    {_SAVED_LIST}
                    WHERE saved.list_id = ({_LATEST_LIST_ID})
                    ORDER BY finalist.position
                    """,
                    song_passage_key(song_passage),
                ).fetchall()
                return _finalist_list(rows)
        except Error as error:
            raise TakeReviewStorageError(
                "Could not open the saved finalist list."
            ) from error

    def find_keeper(self, song_passage: SongPassage) -> AudioRevisionRef | None:
        try:
            with self._connect() as connection:
                row = connection.execute(
                    f"""
                    SELECT review.take_id, review.audio_revision
                    FROM saved_finalist_lists AS saved
                    JOIN rubric_reviews AS review ON review.review_id = saved.keeper_review_id
                    WHERE saved.list_id = ({_LATEST_LIST_ID})
                    """,
                    song_passage_key(song_passage),
                ).fetchone()
                return None if row is None else audio_revision_from_row(row)
        except Error as error:
            raise TakeReviewStorageError("Could not open the saved keeper.") from error


def _insert_finalists(connection: Connection, finalists: FinalistList) -> None:
    keeper_review_id = next(
        entry.review_id
        for entry in finalists.finalists
        if entry.audio_revision == finalists.keeper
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
            *song_passage_key(finalists.song_passage),
            finalists.rubric.name,
            finalists.rubric.revision,
            keeper_review_id,
        ),
    ).rowcount
    if inserted:
        connection.executemany(
            "INSERT INTO saved_finalists (list_id, position, review_id) VALUES (?, ?, ?)",
            (
                (finalists.list_id, position, entry.review_id)
                for position, entry in enumerate(finalists.finalists)
            ),
        )


def _finalist_list(rows: list[Row]) -> FinalistList | None:
    if not rows:
        return None
    chosen = next(row for row in rows if row["chosen"])
    return FinalistList.reconstitute(
        list_id=chosen["list_id"],
        song_passage=song_passage_from_row(chosen),
        rubric=rubric_from_row(chosen),
        finalists=tuple(_entry(row) for row in rows),
        keeper=audio_revision_from_row(chosen),
    )


def _entry(row: Row) -> FinalistEntry:
    return FinalistEntry(
        row["review_id"],
        song_passage_from_row(row),
        audio_revision_from_row(row),
        rubric_from_row(row),
        row["score"],
        row["reason"],
    )
