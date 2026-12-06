"""Store registered takes and their exact arrangements in SQLite."""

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

from .sqlite import write_transaction


class SqliteTakeStore:
    def __init__(
        self, connect: Callable[[], AbstractContextManager[Connection]]
    ) -> None:
        self._connect = connect

    def register(self, take: Take, arrangement: Arrangement, wav_location: str) -> None:
        revision = take.original_audio
        if take.arrangement_revision != arrangement.revision:
            raise ValueError("The take does not reference this arrangement revision.")
        try:
            with self._connect() as connection, write_transaction(connection):
                _register_arrangement(connection, arrangement)
                written = connection.execute(
                    """
                    INSERT INTO registered_takes (
                        take_id, audio_revision, arrangement_id, arrangement_revision,
                        wav_location
                    ) VALUES (?, ?, ?, ?, ?)
                    ON CONFLICT (take_id) DO UPDATE SET wav_location = excluded.wav_location
                    WHERE audio_revision = excluded.audio_revision
                        AND arrangement_id = excluded.arrangement_id
                        AND arrangement_revision = excluded.arrangement_revision
                    """,
                    (
                        revision.take_id,
                        revision.revision,
                        take.arrangement_revision.arrangement_id,
                        take.arrangement_revision.revision,
                        wav_location,
                    ),
                )
                if written.rowcount == 0:
                    raise ValueError(
                        f"Take {revision.take_id!r} already has a different "
                        "audio or arrangement revision."
                    )
        except Error as error:
            raise TakeReviewStorageError(
                f"Could not register take {revision.take_id!r}."
            ) from error

    def find_take(self, take_id: str) -> Take:
        try:
            with self._connect() as connection:
                row = _find_take_row(connection, take_id)
                if row is None:
                    raise KeyError(take_id)
                return _take(row)
        except Error as error:
            raise TakeReviewStorageError(f"Could not read take {take_id!r}.") from error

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
                arrangement = _find_arrangement(connection, take.arrangement_revision)
                if arrangement is None:
                    raise KeyError(take.arrangement_revision)
                return take, arrangement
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
    return Take(
        ArrangementRevision(row["arrangement_id"], row["arrangement_revision"]),
        AudioRevisionRef(row["take_id"], row["audio_revision"]),
    )


def _find_arrangement(
    connection: Connection, revision: ArrangementRevision
) -> Arrangement | None:
    parameters = (revision.arrangement_id, revision.revision)
    row = connection.execute(
        "SELECT * FROM arrangement_revisions WHERE arrangement_id = ? AND revision = ?",
        parameters,
    ).fetchone()
    if row is None:
        return None

    edition = row["edition"]
    placements = connection.execute(
        """
        SELECT * FROM arrangement_placements
        WHERE arrangement_id = ? AND arrangement_revision = ? ORDER BY position
        """,
        parameters,
    )
    return Arrangement(
        revision,
        SongPassage(
            PassagePlanRevision(row["plan_id"], row["plan_revision"]),
            ScriptureRange(edition, row["source_start"], row["source_stop"]),
        ),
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


def _register_arrangement(connection: Connection, arrangement: Arrangement) -> None:
    existing = _find_arrangement(connection, arrangement.revision)
    if existing is not None:
        if existing != arrangement:
            raise ValueError(
                f"Arrangement {arrangement.revision.arrangement_id!r} "
                f"revision {arrangement.revision.revision!r} already has different content."
            )
        return

    passage = arrangement.song_passage
    scripture = passage.scripture
    identity = (arrangement.revision.arrangement_id, arrangement.revision.revision)
    connection.execute(
        """
        INSERT INTO arrangement_revisions (
            arrangement_id, revision, plan_id, plan_revision, edition,
            source_start, source_stop, scripture_words
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            *identity,
            passage.plan_revision.plan_id,
            passage.plan_revision.revision,
            scripture.edition,
            scripture.start,
            scripture.stop,
            json.dumps(arrangement.scripture_words, ensure_ascii=False),
        ),
    )
    connection.executemany(
        """
        INSERT INTO arrangement_placements (
            arrangement_id, arrangement_revision, position, section, voice, source_start,
            source_stop, repeat
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            (
                *identity,
                position,
                placement.section,
                placement.voice,
                placement.source.start,
                placement.source.stop,
                placement.repeat,
            )
            for position, placement in enumerate(arrangement.placements)
        ),
    )
