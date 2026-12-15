from dataclasses import FrozenInstanceError, replace

import pytest

from bible_music.domain.arrangement import (
    Arrangement,
    ExpectedWord,
    LyricPlacement,
    RefrainPlacement,
    ScriptureEcho,
    ScriptureUse,
)
from bible_music.domain.artist_proposal import ArtistProposal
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

pytestmark = [pytest.mark.unit, pytest.mark.q2]


@pytest.fixture
def song() -> SongPassage:
    return SongPassage(
        PassagePlanRevision("selected", "3"), ScriptureRange("edition", 5, 9)
    )


@pytest.fixture
def terminal() -> Treatment:
    brief = ProducerBrief(
        Direction(Authority.FIXED, "Single terminal chorus"),
        Direction(Authority.FIXED, "Acoustic folk"),
        Direction(Authority.DELEGATED),
    )
    return Treatment(
        brief, Structure.TERMINAL, "Acoustic folk", "Use a light fingerstyle guitar."
    )


def test_producer_fixes_a_single_terminal_chorus(
    song: SongPassage, terminal: Treatment
) -> None:
    verse = LyricPlacement("Verse", "Lead", ScriptureRange("edition", 5, 7))
    chorus = LyricPlacement("Chorus", "Lead", ScriptureRange("edition", 7, 9))
    approved = Arrangement.create(
        "1", song, ("We", "sing", "for", "joy."), (verse, chorus), terminal
    )

    assert approved.treatment == terminal
    assert approved.placement_words(1) == ("for", "joy.")
    with pytest.raises(ValueError, match="single chorus at the end"):
        replace(approved, placements=(chorus, verse))


def test_approved_custom_refrain_preserves_its_own_origin(
    song: SongPassage, terminal: Treatment
) -> None:
    brief = replace(
        terminal.brief,
        structure=Direction(Authority.FIXED, "Shared custom refrain"),
        refrain="Sing, sing!",
    )
    treatment = replace(terminal, brief=brief, structure=Structure.REFRAIN)
    verse = LyricPlacement("Verse", "lead", song.scripture)
    refrain = RefrainPlacement("Refrain", "all", " ".join(("Sing,", "sing!")))

    arrangement = Arrangement.reconstitute(
        "approved",
        "2",
        song,
        ("We", "sing", "for", "joy."),
        (verse, refrain),
        treatment,
    )
    assert arrangement.placements[-1].overlaps_with is None
    assert arrangement.treatment == treatment
    assert arrangement.placement_words(1) == ("Sing,", "sing!")
    assert arrangement.expected_words() == (
        ExpectedWord("We", 5, 0),
        ExpectedWord("sing", 6, 0),
        ExpectedWord("for", 7, 0),
        ExpectedWord("joy", 8, 0),
        ExpectedWord("Sing", None, 1),
        ExpectedWord("sing", None, 1),
    )
    for unauthorized in ("Good!", "Sing, sing! Again!"):
        with pytest.raises(ValueError, match="authorized"):
            replace(
                arrangement, placements=(verse, replace(refrain, text=unauthorized))
            )


def test_producer_can_fix_explicit_choices_inside_a_verbatim_prompt(
    terminal: Treatment,
) -> None:
    prompt = "  Genre: Neo soul \nstructure: Verse only \n  Give it room.  "
    brief = ProducerBrief(
        Direction(Authority.DELEGATED),
        Direction(Authority.GUIDED, "warm"),
        Direction(Authority.FIXED, prompt),
    )

    assert brief.fixed_structure == Structure.VERSE
    assert brief.fixed_genre == "Neo soul"
    assert brief.prompt.text == prompt
    assert terminal.brief.fixed_structure == Structure.TERMINAL
    assert terminal.brief.fixed_genre == "Acoustic folk"


@pytest.mark.parametrize(
    ("prompt", "choice"),
    [
        ("Genre: Rock", "genre"),
        ("Genre: A cappella", "genre"),
        ("Structure: Verse only", "structure"),
        ("Genre: Acoustic folk\nGenre: Pop", "genre"),
    ],
)
def test_fixed_directions_conflict_before_the_artist_proposes(
    terminal: Treatment, prompt: str, choice: str
) -> None:
    with pytest.raises(ValueError, match=f"fixed {choice}.*fixed prompt"):
        replace(terminal.brief, prompt=Direction(Authority.FIXED, prompt))


@pytest.mark.parametrize(
    ("authority", "text"),
    [(Authority.FIXED, ""), (Authority.GUIDED, "  "), (Authority.DELEGATED, "Pop")],
)
def test_an_incomplete_or_ambiguous_direction_needs_correction(
    authority: Authority, text: str
) -> None:
    with pytest.raises(ValueError, match="direction"):
        Direction(authority, text)


def test_fixed_prompt_directives_only_apply_on_explicit_labeled_lines(
    terminal: Treatment,
) -> None:
    choice = Direction(Authority.DELEGATED)
    for prompt in (
        Direction(Authority.GUIDED, "Structure: Verse only\nGenre: Neo soul"),
        Direction(Authority.FIXED, "Genre\nThink genre: folk.\nStructure"),
        choice,
    ):
        brief = ProducerBrief(choice, choice, prompt)
        assert brief.fixed_structure is None
        assert brief.fixed_genre is None

    prompt = Direction(
        Authority.FIXED, "  Genre : acoustic FOLK\nStructure: single terminal chorus"
    )
    brief = replace(terminal.brief, prompt=prompt)
    assert brief.fixed_genre == "Acoustic folk"
    assert replace(brief, structure=choice).fixed_structure == Structure.TERMINAL


@pytest.mark.parametrize(
    ("directive", "error"),
    [
        ("Structure: Ballad", "Unknown fixed structure"),
        ("Genre:", "fixed prompt"),
        ("Structure: Shared custom refrain", "authorize"),
    ],
)
def test_producer_resolves_incomplete_fixed_prompt_before_proposal(
    directive: str, error: str
) -> None:
    open_choice = Direction(Authority.DELEGATED)
    with pytest.raises(ValueError, match=error):
        ProducerBrief(open_choice, open_choice, Direction(Authority.FIXED, directive))


@pytest.mark.parametrize(
    ("choice", "substitute"),
    [
        ("genre", "Country"),
        ("genre", "A cappella"),
        ("prompt", "  Another song"),
        ("structure", Structure.VERSE),
        ("prompt", "Use a guitar."),
    ],
)
def test_wide_latitude_keeps_every_fixed_choice_verbatim(
    terminal: Treatment, choice: str, substitute: str
) -> None:
    prompt = "  Use a guitar.\n"
    brief = replace(
        terminal.brief,
        prompt=Direction(Authority.FIXED, prompt),
        latitude=Latitude.WIDE,
    )
    treatment = replace(terminal, brief=brief, prompt=prompt)
    with pytest.raises(ValueError, match=f"fixed {choice}"):
        replace(treatment, **{choice: substitute})


@pytest.mark.parametrize(
    ("choice", "invalid"),
    [("genre", "  "), ("prompt", ""), ("structure", Structure.REFRAIN)],
)
def test_delegation_still_requires_a_complete_authorized_treatment(
    choice: str, invalid: str
) -> None:
    delegated = Direction(Authority.DELEGATED)
    brief = ProducerBrief(delegated, delegated, delegated, Latitude.WIDE)
    treatment = Treatment(brief, Structure.VERSE, "Acoustic folk", "Use a guitar.")
    with pytest.raises(ValueError, match=r"genre|prompt|refrain"):
        replace(treatment, **{choice: invalid})


@pytest.mark.parametrize(
    "case",
    [
        "early",
        "missing",
        "twice",
        "wrong section",
        "no permission",
        "different structure",
    ],
)
def test_refrain_permission_applies_only_to_the_terminal_refrain(
    song: SongPassage, terminal: Treatment, case: str
) -> None:
    brief = replace(
        terminal.brief, structure=Direction(Authority.DELEGATED), refrain="Sing"
    )
    treatment = replace(terminal, brief=brief, structure=Structure.REFRAIN)
    verse = LyricPlacement("Verse", "Lead", song.scripture)
    refrain = RefrainPlacement("Refrain", "Choir", "Sing")
    placements = {
        "early": (refrain, verse),
        "twice": (verse, refrain, refrain),
        "missing": (verse,),
        "wrong section": (verse, replace(refrain, section="Verse")),
        "no permission": (verse, refrain),
        "different structure": (verse, refrain),
    }[case]
    if case == "no permission":
        treatment = terminal
    elif case == "different structure":
        treatment = replace(treatment, structure=Structure.VERSE)
    with pytest.raises(ValueError, match="refrain"):
        Arrangement.create(
            "1", song, ("We", "sing", "for", "joy."), placements, treatment
        )


def test_each_repeated_chorus_reuses_the_same_declared_source(
    song: SongPassage, terminal: Treatment
) -> None:
    brief = replace(
        terminal.brief, structure=Direction(Authority.FIXED, Structure.REPEATED)
    )
    treatment = replace(terminal, brief=brief, structure=Structure.REPEATED)
    chorus = LyricPlacement("Chorus", "Choir", ScriptureRange("edition", 5, 7))
    verse = LyricPlacement("Verse", "Lead", ScriptureRange("edition", 7, 9))
    repeat = replace(chorus, origin=ScriptureUse.REPEAT)
    approved = Arrangement.create(
        "1", song, ("We", "sing", "for", "joy."), (chorus, verse, repeat), treatment
    )
    assert approved.expected_words()[-2:] == (
        ExpectedWord("We", 5, 2),
        ExpectedWord("sing", 6, 2),
    )

    with pytest.raises(ValueError, match="repeated chorus"):
        replace(approved, placements=(chorus, verse))
    with pytest.raises(ValueError, match="repeated chorus"):
        replace(
            approved, placements=(chorus, verse, replace(repeat, source=verse.source))
        )
    with pytest.raises(ValueError, match="repeated chorus"):
        replace(approved, placements=(chorus, replace(verse, section="Chorus")))


@pytest.mark.parametrize("section", ["Chorus", "Refrain", "Unspecified"])
def test_an_artist_cannot_change_a_fixed_verse_only_structure(
    song: SongPassage, terminal: Treatment, section: str
) -> None:
    brief = replace(terminal.brief, structure=Direction(Authority.FIXED, "Verse only"))
    treatment = replace(terminal, brief=brief, structure=Structure.VERSE)
    verse = LyricPlacement(section, "Lead", song.scripture)
    with pytest.raises(ValueError, match="section"):
        Arrangement.create(
            "1", song, ("We", "sing", "for", "joy."), (verse,), treatment
        )


def test_producer_can_locate_the_first_omitted_source_word(
    song: SongPassage, terminal: Treatment
) -> None:
    verse = LyricPlacement("Verse", "Lead", ScriptureRange("edition", 5, 6))
    chorus = LyricPlacement("Chorus", "Choir", ScriptureRange("edition", 8, 9))
    with pytest.raises(ValueError, match="missing “sing” at word 7"):
        Arrangement.create(
            "1", song, ("We", "sing", "for", "joy."), (verse, chorus), terminal
        )


def test_terminal_chorus_can_include_an_overlapping_echo(
    song: SongPassage, terminal: Treatment
) -> None:
    verse = LyricPlacement("Verse", "Lead", ScriptureRange("edition", 5, 7))
    chorus = LyricPlacement("Chorus", "Lead", ScriptureRange("edition", 7, 9))
    echo = LyricPlacement(
        "Chorus",
        "Choir",
        ScriptureRange("edition", 8, 9),
        ScriptureEcho(1),
        overlaps_with=1,
    )
    arrangement = Arrangement.create(
        "1", song, ("We", "sing", "for", "joy."), (verse, chorus, echo), terminal
    )
    assert arrangement.expected_words()[-1] == ExpectedWord("joy", 8, 2)
    with pytest.raises(ValueError, match="single chorus at the end"):
        replace(
            arrangement,
            placements=(verse, chorus, replace(chorus, origin=ScriptureUse.REPEAT)),
        )


def test_a_verse_echo_cannot_masquerade_as_a_terminal_chorus(
    song: SongPassage, terminal: Treatment
) -> None:
    verse = LyricPlacement("Verse", "Lead", ScriptureRange("edition", 5, 7))
    chorus = LyricPlacement("Chorus", "Lead", ScriptureRange("edition", 7, 9))
    echo = LyricPlacement(
        "Chorus", "Choir", ScriptureRange("edition", 5, 6), ScriptureEcho(1)
    )
    with pytest.raises(ValueError, match="chorus"):
        Arrangement.create(
            "1", song, ("We", "sing", "for", "joy."), (chorus, verse, echo), terminal
        )


def test_an_echo_can_follow_the_chorus_but_cannot_move_it_after_a_verse(
    song: SongPassage, terminal: Treatment
) -> None:
    verse = LyricPlacement("Verse", "Lead", ScriptureRange("edition", 5, 7))
    chorus = LyricPlacement("Chorus", "Lead", ScriptureRange("edition", 7, 9))
    echo = LyricPlacement(
        "Chorus", "Choir", ScriptureRange("edition", 7, 8), ScriptureEcho(0)
    )
    with pytest.raises(ValueError, match="chorus"):
        Arrangement.create(
            "1", song, ("We", "sing", "for", "joy."), (chorus, verse, echo), terminal
        )


def test_proposal_and_recorded_directions_are_immutable(terminal: Treatment) -> None:
    proposal = ArtistProposal(Structure.TERMINAL, "Acoustic folk", "Quiet", ())
    refrain = RefrainPlacement("Refrain", "Choir", "Sing")
    for value, attribute in (
        (terminal, "genre"),
        (terminal.brief, "refrain"),
        (terminal.brief.prompt, "text"),
        (proposal, "prompt"),
        (refrain, "text"),
    ):
        with pytest.raises(FrozenInstanceError):
            setattr(value, attribute, "Changed")


@pytest.mark.parametrize("refrain", ["", "   ", "!!"])
def test_a_refrain_needs_explicit_words_even_when_the_structure_is_fixed(
    terminal: Treatment, refrain: str
) -> None:
    with pytest.raises(ValueError, match="authorize"):
        replace(
            terminal.brief,
            structure=Direction(Authority.FIXED, Structure.REFRAIN),
            refrain=refrain,
        )


@pytest.mark.parametrize("voice", ["", "  "])
def test_placements_need_a_named_voice(
    song: SongPassage, terminal: Treatment, voice: str
) -> None:
    chorus = LyricPlacement("Chorus", voice, song.scripture)
    with pytest.raises(ValueError, match="voice"):
        Arrangement.create(
            "1", song, ("We", "sing", "for", "joy."), (chorus,), terminal
        )


def test_delegate_cannot_supply_an_unrecognized_structure() -> None:
    choice = Direction(Authority.DELEGATED)
    brief = ProducerBrief(choice, choice, choice)
    with pytest.raises(ValueError, match="structure"):
        Treatment(brief, "unknown", "Gospel", "Describe every phrase.")


def test_unrecognized_authority_cannot_override_a_producer_choice() -> None:
    with pytest.raises(ValueError, match="authority"):
        Direction("Unknown", "Folk")


@pytest.mark.parametrize(
    ("printed", "lyrics"),
    [
        pytest.param("“Don’t”", ("Don’t",), id="curly-apostrophe"),
        pytest.param("'Don't'", ("Don't",), id="internal-apostrophe-only"),
        pytest.param("well-known", ("well-known",), id="hyphen-minus"),
        pytest.param("well‐known", ("well", "known"), id="unicode-hyphen"),
        pytest.param("give—thanks", ("give", "thanks"), id="em-dash"),
        pytest.param("cafe\u0301.”", ("café",), id="composed-accent"),
        pytest.param("i\u0307sa", ("i\u0307sa",), id="combining-dot"),
    ],
)
def test_lyric_words_keep_their_scripture_position_and_leave_display_text_intact(
    song: SongPassage, terminal: Treatment, printed: str, lyrics: tuple[str, ...]
) -> None:
    display = ("We", "sing", printed, "today.")
    chorus = LyricPlacement("Chorus", "Lead", song.scripture)
    arranged = Arrangement.create("1", song, display, (chorus,), terminal)

    assert arranged.placement_words(0) == display
    assert arranged.expected_words() == (
        ExpectedWord("We", 5, 0),
        ExpectedWord("sing", 6, 0),
        *(ExpectedWord(lyric, 7, 0) for lyric in lyrics),
        ExpectedWord("today", 8, 0),
    )


def test_verse_echo_cannot_be_labelled_chorus_after_a_terminal_chorus(
    song: SongPassage, terminal: Treatment
) -> None:
    verse = LyricPlacement("Verse", "Lead", ScriptureRange("edition", 5, 7))
    chorus = LyricPlacement("Chorus", "Lead", ScriptureRange("edition", 7, 9))
    echo = LyricPlacement("Chorus", "Choir", verse.source, ScriptureEcho(0))
    with pytest.raises(ValueError, match="chorus"):
        Arrangement.create(
            "1", song, ("We", "sing", "for", "joy."), (verse, chorus, echo), terminal
        )


def test_late_gap_identifies_the_absolute_word_and_its_text(
    song: SongPassage, terminal: Treatment
) -> None:
    verse = LyricPlacement("Verse", "Lead", ScriptureRange("edition", 5, 7))
    chorus = LyricPlacement("Chorus", "Lead", ScriptureRange("edition", 8, 9))
    with pytest.raises(ValueError, match="missing “for” at word 8"):
        Arrangement.create(
            "1", song, ("We", "sing", "for", "joy."), (verse, chorus), terminal
        )


def test_three_placements_of_the_same_repeated_chorus_are_authorized(
    song: SongPassage, terminal: Treatment
) -> None:
    brief = replace(
        terminal.brief, structure=Direction(Authority.FIXED, Structure.REPEATED)
    )
    treatment = replace(terminal, brief=brief, structure=Structure.REPEATED)
    chorus = LyricPlacement("Chorus", "Lead", song.scripture)
    repeat = replace(
        chorus, origin=ScriptureUse.REPEAT, source=ScriptureRange("edition", 5, 9)
    )
    arrangement = Arrangement.create(
        "1", song, ("We", "sing", "for", "joy."), (chorus, repeat, repeat), treatment
    )
    assert len(arrangement.expected_words()) == 12


def test_fixed_inputs_compare_by_value_across_the_artist_boundary(
    terminal: Treatment,
) -> None:
    prompt = Direction(Authority.FIXED, "  Keep my tempo. ")
    brief = replace(terminal.brief, prompt=prompt)
    treatment = Treatment(
        brief,
        Structure.TERMINAL,
        " ".join(("Acoustic", "folk")),
        prompt.text.encode().decode(),
    )
    assert treatment.prompt == "  Keep my tempo. "
