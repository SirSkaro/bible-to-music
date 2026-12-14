"""Map the song passage identity stored in the workspace."""

from sqlite3 import Row

from bible_music.domain.scripture import (
    PassagePlanRevision,
    ScriptureRange,
    SongPassage,
)

SONG_PASSAGE_FILTER = """
    plan_id = ? AND plan_revision = ? AND edition = ?
    AND source_start = ? AND source_stop = ?
"""


def song_passage_key(song_passage: SongPassage) -> tuple[str, str, str, int, int]:
    plan = song_passage.plan_revision
    scripture = song_passage.scripture
    return (
        plan.plan_id,
        plan.revision,
        scripture.edition,
        scripture.start,
        scripture.stop,
    )


def song_passage_from_row(row: Row) -> SongPassage:
    return SongPassage(
        PassagePlanRevision(row["plan_id"], row["plan_revision"]),
        ScriptureRange(row["edition"], row["source_start"], row["source_stop"]),
    )
