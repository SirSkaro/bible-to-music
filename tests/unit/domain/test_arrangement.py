import pytest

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

pytestmark = [pytest.mark.unit, pytest.mark.q2]


@pytest.mark.parametrize(
    "words", [("we", "sing", "for"), ("we", "sing", "for", "great", "joy")]
)
def test_arrangement_requires_the_words_of_the_complete_song_passage(
    words: tuple[str, ...],
) -> None:
    source = ScriptureRange("edition", 5, 9)
    passage = SongPassage(PassagePlanRevision("plan", "1"), source)
    revision = ArrangementRevision("arrangement", "1")
    placements = (LyricPlacement("verse", "lead", source),)

    with pytest.raises(ValueError, match="one normalized word for each position"):
        Arrangement(revision, passage, words, placements)
