"""Persist approved passage plans and read their production progress."""

from collections.abc import Callable
from contextlib import AbstractContextManager
from itertools import groupby
from json import dumps, loads
from sqlite3 import Connection, Error, Row

from bible_music.app.passage_planning.errors import PassageStorageError
from bible_music.domain.passage_plan import (
    PassagePlan,
    PassagePlanApproval,
    PermittedEnding,
    PlannedSongPassage,
    SongBoundaryPolicy,
    WordEnding,
)
from bible_music.domain.scripture import ScriptureRange, ScriptureText, ScriptureWord

from .sqlite import write_transaction

_PASSAGES = """
    SELECT plan.*, song.source_start AS song_start, song.source_stop AS song_stop,
           song.ending, song.verse_end, song.pinned,
           EXISTS (
               SELECT 1 FROM saved_finalist_lists AS keeper
               WHERE keeper.plan_id = plan.plan_id AND keeper.plan_revision = plan.plan_revision
                 AND keeper.edition = plan.edition
                 AND keeper.source_start = song.source_start
                 AND keeper.source_stop = song.source_stop
           ) AS has_keeper
    FROM passage_plans AS plan
    JOIN passage_activity USING (plan_id, plan_revision)
    LEFT JOIN planned_song_passages AS song USING (plan_id, plan_revision)
    ORDER BY passage_activity.position DESC, song.source_start
"""


class SqlitePassageStore:
    def __init__(
        self, connect: Callable[[], AbstractContextManager[Connection]]
    ) -> None:
        self._connect = connect

    def save(self, plan: PassagePlan) -> None:
        approval = plan.approval
        if approval is None:
            raise PassageStorageError("Only an approved passage plan can be saved.")
        try:
            with self._connect() as connection, write_transaction(connection):
                connection.execute(
                    """
                    INSERT INTO passage_plans (
                        plan_id, plan_revision, edition, source_reference, source_start,
                        source_stop, permitted_ending, require_verse_end,
                        translation, source_text, source_words
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        plan.plan_id,
                        approval.revision,
                        plan.source.edition,
                        approval.reference,
                        plan.source.start,
                        plan.source.stop,
                        plan.policy.ending.name,
                        plan.policy.require_verse_end,
                        approval.scripture.translation,
                        approval.scripture.paste,
                        _encode_words(approval.scripture.words),
                    ),
                )
                connection.executemany(
                    """
                    INSERT INTO planned_song_passages (
                        plan_id, plan_revision, source_start, source_stop, ending, verse_end, pinned
                    ) VALUES (?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        (
                            plan.plan_id,
                            approval.revision,
                            song.scripture.start,
                            song.scripture.stop,
                            song.ending.name,
                            song.verse_end,
                            song.scripture.stop in plan.pins,
                        )
                        for song in approval.song_passages
                    ),
                )
        except Error as error:
            raise PassageStorageError("Could not save the passage plan.") from error

    def list_passages(
        self,
    ) -> tuple[tuple[PassagePlan, frozenset[ScriptureRange]], ...]:
        try:
            with self._connect() as connection:
                groups = groupby(connection.execute(_PASSAGES), _plan_key)
                return tuple(_plan_with_keepers(tuple(rows)) for _, rows in groups)
        except (Error, KeyError, TypeError, ValueError) as error:
            raise PassageStorageError("Could not read saved passage plans.") from error


def _plan_key(row: Row) -> tuple[str, str]:
    return row["plan_id"], row["plan_revision"]


def _plan_with_keepers(
    rows: tuple[Row, ...],
) -> tuple[PassagePlan, frozenset[ScriptureRange]]:
    first = next(iter(rows))
    edition = first["edition"]
    songs = tuple(
        PlannedSongPassage(
            _song_range(edition, row),
            WordEnding[row["ending"]],
            bool(row["verse_end"]),
        )
        for row in rows
    )
    plan = PassagePlan.reconstitute(
        first["plan_id"],
        ScriptureRange(edition, first["source_start"], first["source_stop"]),
        SongBoundaryPolicy(
            PermittedEnding[first["permitted_ending"]], bool(first["require_verse_end"])
        ),
        frozenset(row["song_stop"] for row in rows if row["pinned"]),
        PassagePlanApproval(
            first["plan_revision"], first["source_reference"], songs, _scripture(first)
        ),
    )
    keepers = frozenset(_song_range(edition, row) for row in rows if row["has_keeper"])
    return plan, keepers


def _song_range(edition: str, row: Row) -> ScriptureRange:
    return ScriptureRange(edition, row["song_start"], row["song_stop"])


def _encode_words(words: tuple[ScriptureWord, ...]) -> str:
    return dumps(
        [(word.text, word.verse, word.ending.name, word.verse_end) for word in words],
        ensure_ascii=False,
    )


def _scripture(row: Row) -> ScriptureText:
    words = tuple(
        ScriptureWord(text, verse, WordEnding[ending], verse_end)
        for text, verse, ending, verse_end in loads(row["source_words"])
    )
    return ScriptureText(row["translation"], row["source_text"], words)
