from dataclasses import FrozenInstanceError, replace

import pytest

from bible_music.app.arranging.commands import (
    ApproveArrangementCommand,
    PreviewArrangementCommand,
)
from bible_music.app.arranging.mapping.arrangement import to_arrangement_view
from bible_music.app.arranging.queries import LatestArrangementQuery
from bible_music.app.arranging.views import (
    BriefView,
    DirectionView,
    LatestArrangementView,
    PlacementView,
)
from bible_music.domain.arrangement import (
    Arrangement,
    LyricPlacement,
    RefrainPlacement,
    ScriptureEcho,
    ScriptureUse,
)
from bible_music.domain.creative_direction import (
    Authority,
    Direction,
    Latitude,
    ProducerBrief,
    Structure,
    Treatment,
)
from bible_music.domain.scripture import (
    PassagePlanRevision,
    ScriptureRange,
    SongPassage,
)

pytestmark = [pytest.mark.unit, pytest.mark.q1]
SONG = SongPassage(PassagePlanRevision("p", "2"), ScriptureRange("studio", 4, 6))
WORDS = ("Sing", "again!")
VERSE = LyricPlacement("Verse", "Lead", SONG.scripture)
PROMPT = "  Quiet\nthen bold. "
DELEGATE = Direction(Authority.DELEGATED)
BRIEF = ProducerBrief(
    DELEGATE,
    Direction(Authority.GUIDED, "Gentle"),
    Direction(Authority.FIXED, PROMPT),
    Latitude.WIDE,
    "Amen, amen!",
)
REFRAIN = RefrainPlacement("Refrain", "Choir", "Amen, amen!")
TREATMENT = Treatment(BRIEF, Structure.REFRAIN, "Folk", PROMPT)


def test_approval_identifies_the_authorized_words_separately_from_scripture() -> None:
    arrangement = Arrangement.create("6", SONG, WORDS, (VERSE, REFRAIN), TREATMENT)
    view = to_arrangement_view(arrangement)
    assert view.placements == (
        PlacementView("Verse", "Lead", "Sing again!", "Scripture", 4, 6),
        PlacementView("Refrain", "Choir", "Amen, amen!", "Custom refrain", None, None),
    )
    assert view.brief == BriefView(
        DirectionView("Delegated", ""),
        DirectionView("Guided", "Gentle"),
        DirectionView("Fixed", "  Quiet\nthen bold. "),
        "Wide",
        "Amen, amen!",
    )


def test_preview_distinguishes_repeat_echo_and_overlap() -> None:
    chorus = LyricPlacement("Chorus", "Lead", SONG.scripture)
    echo = LyricPlacement(
        "Verse",
        "Choir",
        ScriptureRange("studio", 5, 6),
        ScriptureEcho(1),
        overlaps_with=1,
    )
    repeat = replace(chorus, origin=ScriptureUse.REPEAT)
    arrangement = Arrangement.create(
        "2",
        SONG,
        WORDS,
        (chorus, repeat, echo),
        replace(TREATMENT, structure=Structure.REPEATED),
    )
    assert to_arrangement_view(arrangement).placements == (
        PlacementView("Chorus", "Lead", "Sing again!", "Scripture", 4, 6),
        PlacementView("Chorus", "Lead", "Sing again!", "Repeat", 4, 6),
        PlacementView("Verse", "Choir", "again!", "Echo of 2", 5, 6, 1),
    )


def test_previews_require_an_arrangement_directed_by_the_producer() -> None:
    legacy = Arrangement.create("3", SONG, WORDS, (VERSE,))
    with pytest.raises(ValueError, match="brief"):
        to_arrangement_view(legacy)


VIEW = to_arrangement_view(
    Arrangement.create("6", SONG, WORDS, (VERSE, REFRAIN), TREATMENT)
)


@pytest.mark.parametrize(
    ("value", "field"),
    [
        (PreviewArrangementCommand(SONG, BRIEF), "brief"),
        (ApproveArrangementCommand(SONG, "id"), "arrangement_id"),
        (LatestArrangementQuery(SONG), "song"),
        (LatestArrangementView(VIEW), "arrangement"),
        (VIEW, "structure"),
        (VIEW.placements[0], "start"),
        (VIEW.brief, "prompt"),
        (VIEW.brief.genre, "text"),
    ],
)
def test_an_arrangement_request_or_displayed_approval_cannot_be_edited(
    value: object, field: str
) -> None:
    with pytest.raises(FrozenInstanceError):
        setattr(value, field, None)


def test_the_first_placement_is_numbered_one_for_a_subsequent_echo() -> None:
    echo = LyricPlacement("Verse", "Choir", SONG.scripture, ScriptureEcho(0))
    arrangement = Arrangement.create(
        "2", SONG, WORDS, (VERSE, echo, REFRAIN), TREATMENT
    )
    assert to_arrangement_view(arrangement).placements[1].origin == "Echo of 1"
