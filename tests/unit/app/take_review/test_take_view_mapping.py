from dataclasses import FrozenInstanceError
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
from bible_music.domain.generation_request import GenerationRequest, GeneratorIdentity
from bible_music.domain.scripture import (
    PassagePlanRevision,
    ScriptureRange,
    SongPassage,
)
from bible_music.domain.take import AudioRevision, AudioRevisionRef, Take
from tests.fixtures.treatments import REPEATED_CHORUS

pytestmark = [pytest.mark.unit, pytest.mark.q1]


def test_arrangement_lyrics_resolve_word_offsets_relative_to_the_song_passage() -> None:
    scripture = ScriptureRange("synthetic", 2, 8)
    chorus = ScriptureRange("synthetic", 4, 8)
    revision = ArrangementRevision("arrangement", "v1")
    arrangement = Arrangement.reconstitute(
        revision.arrangement_id,
        revision.revision,
        SongPassage(PassagePlanRevision("plan", "v1"), scripture),
        ("we", "sing", "with", "joy", "and", "thanks"),
        (
            LyricPlacement("verse", "lead", ScriptureRange("synthetic", 2, 4)),
            LyricPlacement("chorus", "lead", chorus),
            LyricPlacement("chorus", "choir", chorus, origin=ScriptureUse.REPEAT),
        ),
        REPEATED_CHORUS,
    )
    take = Take(
        revision,
        AudioRevision(AudioRevisionRef("take", "original"), sha256(b"WAV").hexdigest()),
    )

    request = GenerationRequest(
        revision,
        GeneratorIdentity("service", "Voice", "studio-2"),
        "we sing\nwith joy and thanks\nwith joy and thanks",
        None,
        "One voice",
    )
    view = to_take_view(take, arrangement, take.original_audio, ("run", "job", request))
    generation = view.generation
    assert generation is not None
    assert (generation.run_id, generation.operation_id) == ("run", "job")
    assert generation.generator == "service · Voice · studio-2"
    assert generation.settings == "One voice"
    assert generation.lyrics == "we sing\nwith joy and thanks\nwith joy and thanks"
    assert generation.approved_prompt == "Repeat the chorus in harmony."
    assert generation.sent_prompt is None
    with pytest.raises(FrozenInstanceError):
        generation.generator = "Other"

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


def test_a_custom_refrain_keeps_its_origin_when_opening_a_take() -> None:
    from bible_music.domain.arrangement import RefrainPlacement
    from bible_music.domain.creative_direction import (
        Authority,
        Direction,
        ProducerBrief,
        Structure,
        Treatment,
    )

    source = ScriptureRange("edition", 4, 5)
    delegated = Direction(Authority.DELEGATED)
    brief = ProducerBrief(delegated, delegated, delegated, refrain="Oh joy!")
    arrangement = Arrangement.create(
        "1",
        SongPassage(PassagePlanRevision("plan", "3"), source),
        ("Sing.",),
        (
            LyricPlacement("Verse", "Lead", source),
            RefrainPlacement("Refrain", "Choir", "Oh joy!"),
        ),
        Treatment(brief, Structure.REFRAIN, "Folk", "Sing slowly."),
    )
    take = Take(
        arrangement.revision,
        AudioRevision(AudioRevisionRef("take", "original"), sha256(b"WAV").hexdigest()),
    )
    view = to_take_view(take, arrangement, take.original_audio, None)
    assert view.generation is None
    assert view.arrangement.placements[-1] == ArrangementPlacementView(
        "Refrain", "Choir", ("Oh", "joy!"), PlacementOriginView.REFRAIN
    )
