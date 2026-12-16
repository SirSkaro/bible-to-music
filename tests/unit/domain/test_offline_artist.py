from dataclasses import replace

import pytest

from bible_music.domain.arrangement import (
    LyricPlacement,
    RefrainPlacement,
    ScriptureUse,
)
from bible_music.domain.creative_direction import (
    Authority,
    Direction,
    Latitude,
    ProducerBrief,
    Structure,
)
from bible_music.domain.offline_artist import OfflineArtist
from bible_music.domain.scripture import (
    PassagePlanRevision,
    ScriptureRange,
    SongPassage,
)

pytestmark = [pytest.mark.unit, pytest.mark.q2]

SONG = SongPassage(PassagePlanRevision("plan", "2"), ScriptureRange("studio", 16, 19))
WORDS = ("Begin", "again", "today.")
DELEGATE = Direction(Authority.DELEGATED)
FIXED_TERMINAL_CHORUS = ProducerBrief(
    Direction(Authority.FIXED, Structure.TERMINAL),
    Direction(Authority.FIXED, "Acoustic folk"),
    DELEGATE,
)


def test_offline_artist_proposes_a_terminal_chorus_and_writes_the_prompt() -> None:
    proposal = OfflineArtist().propose(SONG, WORDS, FIXED_TERMINAL_CHORUS)
    assert proposal.structure == Structure.TERMINAL
    assert proposal.genre == "Acoustic folk"
    assert proposal.placements == (
        LyricPlacement("Verse", "Lead", ScriptureRange("studio", 16, 18)),
        LyricPlacement("Chorus", "Lead", ScriptureRange("studio", 18, 19)),
    )
    assert proposal.prompt == (
        "Genre: Acoustic folk\nStructure: Single terminal chorus\n"
        "Sing the arranged words exactly as written with clear diction. "
        "Build gently toward the final phrase."
    )


def test_fixed_prompt_and_shared_refrain_are_used_verbatim() -> None:
    brief = replace(
        FIXED_TERMINAL_CHORUS,
        structure=Direction(Authority.FIXED, Structure.REFRAIN),
        prompt=Direction(Authority.FIXED, "  Play it\nsoftly.  "),
        refrain="Peace, peace!",
    )
    proposal = OfflineArtist().propose(SONG, WORDS, brief)
    assert proposal.prompt == "  Play it\nsoftly.  "
    assert proposal.placements == (
        LyricPlacement("Verse", "Lead", SONG.scripture),
        RefrainPlacement("Refrain", "Lead", "Peace, peace!"),
    )


def test_repeated_chorus_uses_the_opening_span_and_marks_the_return() -> None:
    song = replace(SONG, scripture=ScriptureRange("studio", 16, 21))
    brief = replace(
        FIXED_TERMINAL_CHORUS, structure=Direction(Authority.FIXED, Structure.REPEATED)
    )
    proposal = OfflineArtist().propose(
        song, ("Sing", "again!", "Begin", "again", "today."), brief
    )
    opening = LyricPlacement("Chorus", "Lead", ScriptureRange("studio", 16, 18))
    assert proposal.placements == (
        opening,
        LyricPlacement("Verse", "Lead", ScriptureRange("studio", 18, 21)),
        replace(opening, origin=ScriptureUse.REPEAT),
    )


@pytest.mark.parametrize(
    "structure,sections",
    [
        (Structure.VERSE, ["Verse"]),
        (Structure.TERMINAL, ["Chorus"]),
        (Structure.REPEATED, ["Chorus", "Chorus"]),
    ],
)
def test_one_word_passage_never_creates_an_empty_section(
    structure: Structure, sections: list[str]
) -> None:
    song = replace(SONG, scripture=ScriptureRange("studio", 1, 2))
    brief = replace(
        FIXED_TERMINAL_CHORUS, structure=Direction(Authority.FIXED, structure)
    )
    proposal = OfflineArtist().propose(song, ("Sing!",), brief)
    assert [p.section for p in proposal.placements] == sections
    assert all(p.source == song.scripture for p in proposal.placements)


@pytest.mark.parametrize(
    ("latitude", "genre", "structure"),
    [
        (Latitude.NARROW, "Acoustic folk", Structure.VERSE),
        (Latitude.BALANCED, "Chamber folk", Structure.TERMINAL),
        (Latitude.WIDE, "Gospel soul", Structure.REPEATED),
    ],
)
def test_latitude_varies_the_delegated_treatment(
    latitude: Latitude, genre: str, structure: Structure
) -> None:
    proposal = OfflineArtist().propose(
        SONG, WORDS, ProducerBrief(DELEGATE, DELEGATE, DELEGATE, latitude)
    )
    assert (proposal.genre, proposal.structure) == (genre, structure)


@pytest.mark.parametrize("latitude", list(Latitude))
def test_latitude_preserves_the_fixed_genre_and_structure(latitude: Latitude) -> None:
    brief = replace(FIXED_TERMINAL_CHORUS, latitude=latitude)
    proposal = OfflineArtist().propose(SONG, WORDS, brief)
    assert (proposal.genre, proposal.structure) == ("Acoustic folk", Structure.TERMINAL)


@pytest.mark.parametrize(
    ("prompt", "genre", "structure"),
    [
        pytest.param(
            "  Genre: Jazz\nStructure: Verse only\n\u00a0Just a piano. ",
            "Jazz",
            Structure.VERSE,
            id="both-fixed",
        ),
        pytest.param("Genre: Jazz", "Jazz", Structure.TERMINAL, id="guided-structure"),
        pytest.param(
            "Structure: Verse only", "EDM", Structure.VERSE, id="guided-genre"
        ),
    ],
)
def test_artist_uses_guidance_only_for_choices_left_open_by_the_fixed_prompt(
    prompt: str, genre: str, structure: Structure
) -> None:
    brief = ProducerBrief(
        Direction(Authority.GUIDED, "End with one chorus"),
        Direction(Authority.GUIDED, "Let EDM lead"),
        Direction(Authority.FIXED, prompt),
        Latitude.WIDE,
    )
    proposal = OfflineArtist().propose(SONG, WORDS, brief)
    assert (proposal.genre, proposal.structure, proposal.prompt) == (
        genre,
        structure,
        prompt,
    )


@pytest.mark.parametrize(
    ("direction", "structure"),
    [
        ("repeat the chorus", Structure.REPEATED),
        ("No chorus", Structure.VERSE),
        ("End with one chorus", Structure.TERMINAL),
        ("Use the shared refrain", Structure.REFRAIN),
    ],
)
def test_the_artist_follows_structure_guidance(
    direction: str, structure: Structure
) -> None:
    brief = ProducerBrief(
        Direction(Authority.GUIDED, direction),
        DELEGATE,
        DELEGATE,
        Latitude.NARROW,
        "Amen!",
    )
    proposal = OfflineArtist().propose(SONG, WORDS, brief)
    assert proposal.structure == structure
    assert direction in proposal.prompt


def test_the_generated_prompt_includes_each_direction_once() -> None:
    brief = ProducerBrief(
        Direction(Authority.GUIDED, "End with one chorus"),
        Direction(Authority.GUIDED, "Let EDM lead and experiment with brass"),
        Direction(Authority.GUIDED, "Build slowly."),
        Latitude.NARROW,
    )
    proposal = OfflineArtist().propose(SONG, WORDS, brief)
    assert proposal.genre == "EDM"
    assert proposal.prompt.splitlines() == [
        "Genre: EDM",
        "Structure: Single terminal chorus",
        "Sing the arranged words exactly as written with clear diction. Keep one steady melody.",
        "End with one chorus",
        "Let EDM lead and experiment with brass",
        "Build slowly.",
    ]


@pytest.mark.parametrize(
    "structure, chorus_start, chorus_stop",
    [
        (Structure.REPEATED, 6, 8),
        (Structure.TERMINAL, 8, 10),
    ],
)
def test_chorus_uses_a_third_rounded_up_inside_the_selected_song(
    structure: Structure, chorus_start: int, chorus_stop: int
) -> None:
    song = replace(SONG, scripture=ScriptureRange("studio", 6, 10))
    brief = replace(
        FIXED_TERMINAL_CHORUS, structure=Direction(Authority.FIXED, structure)
    )
    proposal = OfflineArtist().propose(
        song, ("Come", "home", "today", "please."), brief
    )
    assert proposal.placements[-1].source == ScriptureRange(
        "studio", chorus_start, chorus_stop
    )
