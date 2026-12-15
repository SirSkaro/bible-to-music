"""Read approved song passages and persist the arrangements they authorize."""

from collections.abc import Callable
from contextlib import AbstractContextManager
from json import dumps, loads
from sqlite3 import Connection, Error, Row
from typing import Optional

from bible_music.app.arranging.errors import ArrangementStorageError
from bible_music.domain.arrangement import (
    Arrangement,
    ArrangementRevision,
    LyricPlacement,
    Placement,
    RefrainPlacement,
    ScriptureEcho,
    ScriptureUse,
)
from bible_music.domain.creative_direction import (
    Authority,
    Direction,
    Latitude,
    ProducerBrief,
    Structure,
    Treatment,
)
from bible_music.domain.scripture import ScriptureRange, SongPassage

from ._song_passage import SONG_PASSAGE_FILTER, song_passage_from_row, song_passage_key
from .sqlite import write_transaction


class SqliteArrangementStore:
    def __init__(
        self, connect: Callable[[], AbstractContextManager[Connection]]
    ) -> None:
        self._connect = connect

    def song_words(self, song: SongPassage) -> tuple[str, ...]:
        try:
            with self._connect() as connection:
                return _song_words(connection, song)
        except Error as error:
            raise ArrangementStorageError("Could not read the song passage.") from error

    def save_arrangement(self, arrangement: Arrangement) -> None:
        if arrangement.treatment is None:
            raise ArrangementStorageError("An approval needs a producer brief.")
        try:
            with self._connect() as connection, write_transaction(connection):
                words = _song_words(connection, arrangement.song_passage)
                if words != arrangement.scripture_words:
                    raise ArrangementStorageError(
                        "The approved words differ from this song passage."
                    )
                _save_performance(connection, arrangement)
                _save_approval(connection, arrangement.revision, arrangement.treatment)
        except Error as error:
            raise ArrangementStorageError("Could not save the arrangement.") from error

    def latest_arrangement(self, song: SongPassage) -> Optional[Arrangement]:
        try:
            with self._connect() as connection:
                row = connection.execute(
                    f"""
                    SELECT arrangement_id, revision
                    FROM approved_arrangements JOIN arrangement_revisions USING (arrangement_id, revision)
                    WHERE {SONG_PASSAGE_FILTER}
                    ORDER BY position DESC LIMIT 1
                    """,
                    song_passage_key(song),
                ).fetchone()
                if row is None:
                    return None
                return load_arrangement(connection, ArrangementRevision(*row))
        except (Error, KeyError, ValueError, TypeError) as error:
            raise ArrangementStorageError(
                "Could not read the approved arrangement."
            ) from error


def _save_performance(connection: Connection, arrangement: Arrangement) -> None:
    revision = arrangement.revision
    key = (revision.arrangement_id, revision.revision)
    connection.execute(
        """
        INSERT INTO arrangement_revisions (
            arrangement_id, revision, plan_id, plan_revision, edition,
            source_start, source_stop, scripture_words
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            *key,
            *song_passage_key(arrangement.song_passage),
            dumps(arrangement.scripture_words),
        ),
    )
    for position, placement in enumerate(arrangement.placements):
        connection.execute(
            """
            INSERT INTO arrangement_placements (
                arrangement_id, arrangement_revision, position, section, voice,
                source_start, source_stop, origin, echo_of, overlaps_with
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                *key,
                position,
                placement.section,
                placement.voice,
                *_origin(placement),
                placement.overlaps_with,
            ),
        )


def _origin(
    placement: Placement,
) -> tuple[Optional[int], Optional[int], str, Optional[int]]:
    if isinstance(placement, RefrainPlacement):
        return None, None, "refrain", None
    source = placement.source
    origin = placement.origin
    if isinstance(origin, ScriptureEcho):
        return source.start, source.stop, "echo", origin.earlier_placement
    return source.start, source.stop, origin.value, None


def _save_approval(
    connection: Connection, revision: ArrangementRevision, treatment: Treatment
) -> None:
    brief = treatment.brief
    connection.execute(
        """
        INSERT INTO approved_arrangements (
            arrangement_id, revision, structure_authority, structure_direction,
            genre_authority, genre_direction, prompt_authority, prompt_direction,
            latitude, refrain, structure, genre, prompt
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            revision.arrangement_id,
            revision.revision,
            brief.structure.authority.name,
            brief.structure.text,
            brief.genre.authority.name,
            brief.genre.text,
            brief.prompt.authority.name,
            brief.prompt.text,
            brief.latitude.name,
            brief.refrain,
            treatment.structure.name,
            treatment.genre,
            treatment.prompt,
        ),
    )


def _song_words(connection: Connection, song: SongPassage) -> tuple[str, ...]:
    rows = connection.execute(
        """
        SELECT word.value ->> 0
        FROM passage_plans AS plan
        JOIN planned_song_passages AS song USING (plan_id, plan_revision)
        JOIN json_each(plan.source_words) AS word
          ON plan.source_start + word.key >= song.source_start
         AND plan.source_start + word.key < song.source_stop
        WHERE plan.plan_id = ? AND plan.plan_revision = ? AND plan.edition = ?
          AND song.source_start = ? AND song.source_stop = ?
        ORDER BY word.key
        """,
        song_passage_key(song),
    )
    words = tuple(text for (text,) in rows)
    if not words:
        raise KeyError(song)
    return words


def load_arrangement(
    connection: Connection, revision: ArrangementRevision
) -> Arrangement:
    parameters = (revision.arrangement_id, revision.revision)
    row = connection.execute(
        """
        SELECT * FROM arrangement_revisions
        LEFT JOIN approved_arrangements USING (arrangement_id, revision)
        WHERE arrangement_id = ? AND revision = ?
        """,
        parameters,
    ).fetchone()
    if row is None:
        raise KeyError(revision)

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
        song_passage_from_row(row),
        tuple(loads(row["scripture_words"])),
        tuple(_placement(placement, row) for placement in placements),
        _treatment(row),
    )


def _placement(row: Row, arrangement: Row) -> Placement:
    origin = row["origin"]
    if origin == "refrain":
        return RefrainPlacement(row["section"], row["voice"], arrangement["refrain"])
    return LyricPlacement(
        row["section"],
        row["voice"],
        ScriptureRange(arrangement["edition"], row["source_start"], row["source_stop"]),
        ScriptureEcho(row["echo_of"]) if origin == "echo" else ScriptureUse(origin),
        overlaps_with=row["overlaps_with"],
    )


def _treatment(row: Row) -> Optional[Treatment]:
    if row["position"] is None:
        return None
    brief = ProducerBrief(
        Direction(Authority[row["structure_authority"]], row["structure_direction"]),
        Direction(Authority[row["genre_authority"]], row["genre_direction"]),
        Direction(Authority[row["prompt_authority"]], row["prompt_direction"]),
        Latitude[row["latitude"]],
        row["refrain"],
    )
    return Treatment(brief, Structure[row["structure"]], row["genre"], row["prompt"])
