"""A planned song with a terminal chorus. Each caller owns its in-memory database."""

from contextlib import nullcontext
from sqlite3 import Connection

from bible_music.domain.arrangement import (
    Arrangement,
    LyricPlacement,
)
from bible_music.domain.creative_direction import (
    Authority,
    Direction,
    Latitude,
    ProducerBrief,
    Structure,
    Treatment,
)
from bible_music.domain.generation_request import (
    GenerationRequest,
    GeneratorIdentity,
)
from bible_music.domain.scripture import (
    PassagePlanRevision,
    ScriptureRange,
    SongPassage,
)
from bible_music.storage_adapter.arrangements import SqliteArrangementStore
from bible_music.storage_adapter.production_runs import SqliteProductionRuns
from bible_music.storage_adapter.sqlite import initialize_schema

SONG = SongPassage(PassagePlanRevision("plan", "2"), ScriptureRange("edition", 7, 10))
WORDS = ("Remember", "these", "words.")


def planned_song(connection: Connection) -> SqliteArrangementStore:
    initialize_schema(connection)
    connection.executescript("""
        INSERT INTO passage_plans VALUES (
            'plan', '2', 'edition', 'Song 1:1–2', 5, 10, 'SENTENCE', 1,
            'Synthetic', '1 Sing now. 2 Remember these words.',
            '[["Sing", "Song 1:1", "OTHER", false],
              ["now.", "Song 1:1", "SENTENCE", true],
              ["Remember", "Song 1:2", "OTHER", false],
              ["these", "Song 1:2", "OTHER", false],
              ["words.", "Song 1:2", "SENTENCE", true]]'
        );
        INSERT INTO planned_song_passages VALUES
            ('plan', '2', 5, 7, 'SENTENCE', 1, 1),
            ('plan', '2', 7, 10, 'SENTENCE', 1, 0);
        """)
    return SqliteArrangementStore(lambda: nullcontext(connection))


def terminal_arrangement() -> Arrangement:
    brief = ProducerBrief(
        structure=Direction(Authority.FIXED, Structure.TERMINAL.value),
        genre=Direction(Authority.GUIDED, "Acoustic instruments"),
        prompt=Direction(Authority.FIXED, "  Gently,\nthen quietly.  "),
        latitude=Latitude.NARROW,
    )
    return Arrangement.create(
        "first",
        SONG,
        WORDS,
        (
            LyricPlacement("Verse", "Lead", ScriptureRange("edition", 7, 9)),
            LyricPlacement("Chorus", "Everyone", ScriptureRange("edition", 9, 10)),
        ),
        Treatment(brief, Structure.TERMINAL, "Folk", "  Gently,\nthen quietly.  "),
    )


TERMINAL = terminal_arrangement()


def ledger_for_approval(
    connection: Connection, approval: Arrangement = TERMINAL
) -> SqliteProductionRuns:
    planned_song(connection).save_arrangement(approval)
    return SqliteProductionRuns(lambda: nullcontext(connection))


def rendered(approval: Arrangement = TERMINAL) -> GenerationRequest:
    return GenerationRequest(
        approval.revision,
        GeneratorIdentity("service", "Studio", "v2"),
        "[Verse]\nRemember these\n[Chorus]\nwords.",
        approval.treatment.prompt,
        "Voices · lead and choir",
    )
