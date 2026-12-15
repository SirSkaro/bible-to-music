"""Variations on a recorded performance for arrangement and review examples."""

from bible_music.domain.arrangement import Arrangement, Placement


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
