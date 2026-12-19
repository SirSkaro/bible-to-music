import pytest

from bible_music.app.generation.ports.outbound import VocalArtist
from bible_music.artist_adapter.vocals import OfflineVocalArtist
from bible_music.domain.arrangement import Arrangement, LyricPlacement
from bible_music.domain.scripture import (
    PassagePlanRevision,
    ScriptureRange,
    SongPassage,
)
from tests.fixtures.treatments import VERSE_ONLY

pytestmark = [pytest.mark.unit, pytest.mark.q2]


@pytest.mark.parametrize(
    ("start", "voice"), [(0, "female"), (3, "male"), (4, "female")]
)
def test_offline_vocal_choice_follows_the_song_start_across_approvals(
    start: int,
    voice: str,
) -> None:
    artist: VocalArtist = OfflineVocalArtist()
    span = ScriptureRange("edition", start, start + 2)
    song = SongPassage(PassagePlanRevision("plan", "1"), span)
    for revision in ("1", "2"):
        approval = Arrangement.create(
            revision,
            song,
            ("Sing", "again."),
            (LyricPlacement("Verse", "Lead", span),),
            VERSE_ONLY,
        )
        assert artist.lead_vocal(approval) == voice
