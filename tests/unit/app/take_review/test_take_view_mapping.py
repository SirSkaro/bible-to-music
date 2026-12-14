from hashlib import sha256

import pytest

from bible_music.app.take_review.mapping.take_view import to_take_view
from bible_music.app.take_review.views import (
    ArrangementPlacementView,
    ArrangementView,
    PlacementOriginView,
)
from bible_music.domain.arrangement import (
    Arrangement,
    ArrangementRevision,
    LyricPlacement,
    ScriptureUse,
)
from bible_music.domain.scripture import (
    PassagePlanRevision,
    ScriptureRange,
    SongPassage,
)
from bible_music.domain.take import AudioRevision, AudioRevisionRef, Take

pytestmark = [pytest.mark.unit, pytest.mark.q1]


def test_arrangement_lyrics_resolve_word_offsets_relative_to_the_song_passage() -> None:
    scripture = ScriptureRange("synthetic", 2, 8)
    chorus = ScriptureRange("synthetic", 4, 8)
    revision = ArrangementRevision("arrangement", "v1")
    arrangement = Arrangement(
        revision,
        SongPassage(PassagePlanRevision("plan", "v1"), scripture),
        ("we", "sing", "with", "joy", "and", "thanks"),
        (
            LyricPlacement("verse", "lead", ScriptureRange("synthetic", 2, 4)),
            LyricPlacement("chorus", "lead", chorus),
            LyricPlacement("chorus", "choir", chorus, origin=ScriptureUse.REPEAT),
        ),
    )
    take = Take(
        revision,
        AudioRevision(AudioRevisionRef("take", "original"), sha256(b"WAV").hexdigest()),
    )

    view = to_take_view(take, arrangement, take.original_audio)

    assert view.arrangement == ArrangementView(
        (
            ArrangementPlacementView(
                "verse", "lead", ("we", "sing"), PlacementOriginView.FIRST_USE
            ),
            ArrangementPlacementView(
                "chorus",
                "lead",
                ("with", "joy", "and", "thanks"),
                PlacementOriginView.FIRST_USE,
            ),
            ArrangementPlacementView(
                "chorus",
                "choir",
                ("with", "joy", "and", "thanks"),
                PlacementOriginView.REPEAT,
            ),
        )
    )
