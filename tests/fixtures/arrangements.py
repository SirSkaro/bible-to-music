"""Variations on a recorded performance for arrangement and review examples."""

from bible_music.domain.arrangement import Arrangement, LyricPlacement, Placement
from bible_music.domain.scripture import (
    PassagePlanRevision,
    ScriptureRange,
    SongPassage,
)
from tests.fixtures.treatments import VERSE_ONLY


def with_placements(original: Arrangement, *placements: Placement) -> Arrangement:
    """Keep the song, treatment and identity cited by the test's take."""
    return Arrangement.reconstitute(
        original.revision.arrangement_id,
        original.revision.revision,
        original.song_passage,
        original.scripture_words,
        placements,
        original.treatment,
    )


def arrangement_with(words: tuple[str, ...]) -> Arrangement:
    source = ScriptureRange("edition", 300, 300 + len(words))
    return Arrangement.reconstitute(
        "arrangement",
        "1",
        SongPassage(PassagePlanRevision("plan", "1"), source),
        words,
        (LyricPlacement("verse", "lead", source),),
        VERSE_ONLY,
    )
