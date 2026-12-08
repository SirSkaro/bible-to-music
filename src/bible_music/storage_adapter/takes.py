"""Read registered takes and their exact arrangements from SQLite."""

import json
from collections.abc import Callable
from contextlib import AbstractContextManager
from sqlite3 import Connection, Error, Row

from bible_music.app.take_review.errors import TakeReviewStorageError
from bible_music.domain.arrangement import (
    Arrangement,
    ArrangementRevision,
    LyricPlacement,
)
from bible_music.domain.scripture import (
    PassagePlanRevision,
    ScriptureRange,
    SongPassage,
)
from bible_music.domain.take import AudioRevisionRef, Take


class SqliteTakeStore:
    def __init__(
        self, connect: Callable[[], AbstractContextManager[Connection]]
    ) -> None:
        self._connect = connect

    def find_take_with_arrangement(self, take_id: str) -> tuple[Take, Arrangement]:
        try:
            with self._connect() as connection:
                row = _find_take_row(connection, take_id)
                if row is None:
                    raise KeyError(take_id)
                take = _take(row)
                return take, _load_arrangement(connection, take.arrangement_revision)
        except Error as error:
            raise TakeReviewStorageError(f"Could not read take {take_id!r}.") from error

    def list_registered_takes(self) -> tuple[tuple[SongPassage, Take], ...]:
        try:
            with self._connect() as connection:
                rows = connection.execute(
                    """
                    SELECT take.take_id, take.audio_revision, take.arrangement_id,
                           take.arrangement_revision, arrangement.plan_id,
                           arrangement.plan_revision, arrangement.edition,
                           arrangement.source_start, arrangement.source_stop
                    FROM registered_takes AS take
                    JOIN arrangement_revisions AS arrangement
                      ON arrangement.arrangement_id = take.arrangement_id
                     AND arrangement.revision = take.arrangement_revision
                    ORDER BY arrangement.plan_id, arrangement.plan_revision,
                             arrangement.edition, arrangement.source_start,
                             arrangement.source_stop, take.take_id
                    """
                )
                return tuple((_song_passage(row), _take(row)) for row in rows)
        except Error as error:
            raise TakeReviewStorageError("Could not list registered takes.") from error

    def load(self, audio_revision: AudioRevisionRef) -> tuple[Take, Arrangement]:
        take_id = audio_revision.take_id
        try:
            with self._connect() as connection:
                row = _find_take_row(connection, take_id)
                if row is None:
                    raise KeyError(audio_revision)
                take = _take(row)
                if take.original_audio != audio_revision:
                    raise KeyError(audio_revision)
                return take, _load_arrangement(connection, take.arrangement_revision)
        except Error as error:
            raise TakeReviewStorageError(f"Could not load take {take_id!r}.") from error

    def wav_location(self, audio_revision: AudioRevisionRef) -> str | None:
        try:
            with self._connect() as connection:
                row = connection.execute(
                    """
                    SELECT wav_location FROM registered_takes
                    WHERE take_id = ? AND audio_revision = ?
                    """,
                    (audio_revision.take_id, audio_revision.revision),
                ).fetchone()
                return None if row is None else row["wav_location"]
        except Error as error:
            raise TakeReviewStorageError(
                f"Could not locate the WAV for take {audio_revision.take_id!r}."
            ) from error


def _find_take_row(connection: Connection, take_id: str) -> Row | None:
    return connection.execute(
        "SELECT * FROM registered_takes WHERE take_id = ?", (take_id,)
    ).fetchone()


def _take(row: Row) -> Take:
    return Take.reconstitute(
        row["take_id"],
        ArrangementRevision(row["arrangement_id"], row["arrangement_revision"]),
        row["audio_revision"],
    )


def _song_passage(row: Row) -> SongPassage:
    return SongPassage(
        PassagePlanRevision(row["plan_id"], row["plan_revision"]),
        ScriptureRange(row["edition"], row["source_start"], row["source_stop"]),
    )


def _load_arrangement(
    connection: Connection, revision: ArrangementRevision
) -> Arrangement:
    parameters = (revision.arrangement_id, revision.revision)
    row = connection.execute(
        "SELECT * FROM arrangement_revisions WHERE arrangement_id = ? AND revision = ?",
        parameters,
    ).fetchone()
    if row is None:
        raise KeyError(revision)

    edition = row["edition"]
    placements = connection.execute(
        """
        SELECT * FROM arrangement_placements
        WHERE arrangement_id = ? AND arrangement_revision = ? ORDER BY position
        """,
        parameters,
    )
    return Arrangement.reconstitute(
        revision.arrangement_id,
        revision.revision,
        _song_passage(row),
        tuple(json.loads(row["scripture_words"])),
        tuple(_placement(placement, edition) for placement in placements),
    )


def _placement(row: Row, edition: str) -> LyricPlacement:
    return LyricPlacement(
        row["section"],
        row["voice"],
        ScriptureRange(edition, row["source_start"], row["source_stop"]),
        bool(row["repeat"]),
    )
