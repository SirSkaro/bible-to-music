"""Independent SQLite starting state for tests that need a one-verse arrangement."""

from json import dumps
from sqlite3 import Connection

from bible_music.domain.arrangement import ArrangementRevision
from bible_music.domain.scripture import SongPassage


def seed_verse_revision(
    connection: Connection,
    revision: ArrangementRevision,
    song: SongPassage,
    words: tuple[str, ...],
) -> None:
    """Seed the revision independently when a test supplies its own placements."""
    connection.execute(
        """
        INSERT INTO arrangement_revisions (
            arrangement_id, revision, plan_id, plan_revision, edition,
            source_start, source_stop, scripture_words,
            structure_authority, structure_direction, genre_authority, genre_direction,
            prompt_authority, prompt_direction, latitude, refrain, structure, genre, prompt
        ) VALUES (
            ?, ?, ?, ?, ?, ?, ?, ?,
            'DELEGATED', '', 'FIXED', 'Folk', 'DELEGATED', '', 'BALANCED', '',
            'VERSE', 'Folk', 'Sing the verse clearly over acoustic guitar.'
        )
        """,
        (
            revision.arrangement_id,
            revision.revision,
            song.plan_revision.plan_id,
            song.plan_revision.revision,
            song.scripture.edition,
            song.scripture.start,
            song.scripture.stop,
            dumps(words),
        ),
    )


def seed_verse_arrangement(
    connection: Connection,
    revision: ArrangementRevision,
    song: SongPassage,
    words: tuple[str, ...],
) -> None:
    seed_verse_revision(connection, revision, song, words)
    connection.execute(
        """
        INSERT INTO arrangement_placements (
            arrangement_id, arrangement_revision, position, section, voice,
            source_start, source_stop, origin
        ) VALUES (?, ?, 0, 'verse', 'lead', ?, ?, 'first_use')
        """,
        (
            revision.arrangement_id,
            revision.revision,
            song.scripture.start,
            song.scripture.stop,
        ),
    )
