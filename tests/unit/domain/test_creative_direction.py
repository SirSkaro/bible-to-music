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
    FixedChoices,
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
from tests.fixtures.arrangements import with_placements
from tests.fixtures.treatments import VERSE_ONLY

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


@pytest.mark.parametrize("repeat", [False, True], ids=["before-verse", "sung-twice"])
def test_a_terminal_chorus_must_appear_once_at_the_end(
    song: SongPassage, terminal: Treatment, repeat: bool
) -> None:
    verse = LyricPlacement("Verse", "Lead", ScriptureRange("edition", 5, 7))
    chorus = LyricPlacement("Chorus", "Lead", ScriptureRange("edition", 7, 9))
    placements = (
        (verse, chorus, replace(chorus, origin=ScriptureUse.REPEAT))
        if repeat
        else (chorus, verse)
    )
    with pytest.raises(ValueError, match="single chorus at the end"):
        Arrangement.create(
            "1", song, ("We", "sing", "for", "joy."), placements, terminal
        )


@pytest.fixture
def shared_refrain(song: SongPassage, terminal: Treatment) -> Arrangement:
    brief = replace(
        terminal.brief,
        structure=Direction(Authority.FIXED, "Shared custom refrain"),
        refrain="Sing, sing!",
    )
    treatment = replace(terminal, brief=brief, structure=Structure.REFRAIN)
    verse = LyricPlacement("Verse", "lead", song.scripture)
    refrain = RefrainPlacement("Refrain", "all", " ".join(("Sing,", "sing!")))

    return Arrangement.reconstitute(
        "approved",
        "2",
        song,
        ("We", "sing", "for", "joy."),
        (verse, refrain),
        treatment,
    )


def test_approved_custom_refrain_preserves_its_own_origin(
    shared_refrain: Arrangement,
) -> None:
    assert shared_refrain.placements[-1].overlaps_with is None
    assert shared_refrain.placement_words(1) == ("Sing,", "sing!")
    assert shared_refrain.expected_words() == (
        ExpectedWord("We", 5, 0),
        ExpectedWord("sing", 6, 0),
        ExpectedWord("for", 7, 0),
        ExpectedWord("joy", 8, 0),
        ExpectedWord("Sing", None, 1),
        ExpectedWord("sing", None, 1),
    )


@pytest.mark.parametrize(
    "unauthorized", ["Good!", "Sing, sing! Again!", "Sing, sing! "]
)
def test_reopening_requires_the_exact_authorized_words(
    shared_refrain: Arrangement, unauthorized: str
) -> None:
    verse, refrain = shared_refrain.placements
    with pytest.raises(ValueError, match="authorized"):
        with_placements(shared_refrain, verse, replace(refrain, text=unauthorized))


def test_fixed_prompt_settles_open_choices_without_rewriting_the_directions() -> None:
    prompt = "  Genre: Neo soul \nstructure: Verse only \n\u00a0 Give it room.  "
    brief = ProducerBrief(
        Direction(Authority.DELEGATED),
        Direction(Authority.GUIDED, "warm"),
        Direction(Authority.FIXED, prompt),
    )

    assert brief.fixed_choices == FixedChoices(Structure.VERSE, "Neo soul", prompt)
    assert brief.structure == Direction(Authority.DELEGATED)
    assert brief.genre == Direction(Authority.GUIDED, "warm")
    assert brief.prompt == Direction(Authority.FIXED, prompt)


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


@pytest.mark.parametrize(
    "prompt",
    [
        pytest.param(
            Direction(Authority.GUIDED, "Structure: Verse only\nGenre: Neo soul"),
            id="guidance",
        ),
        pytest.param(
            Direction(Authority.FIXED, "Genre\nThink genre: folk.\nStructure"),
            id="unlabeled-prose",
        ),
        pytest.param(Direction(Authority.DELEGATED), id="delegated"),
    ],
)
def test_only_explicit_lines_in_a_fixed_prompt_constrain_genre_and_structure(
    prompt: Direction,
) -> None:
    choice = Direction(Authority.DELEGATED)
    brief = ProducerBrief(choice, choice, prompt)
    assert brief.fixed_choices.structure is None
    assert brief.fixed_choices.genre is None


def test_matching_prompt_preserves_the_fixed_genre_as_entered(
    terminal: Treatment,
) -> None:
    prompt = Direction(
        Authority.FIXED, "  Genre : acoustic FOLK\nStructure: single terminal chorus"
    )
    brief = replace(terminal.brief, prompt=prompt)
    assert brief.fixed_choices == FixedChoices(
        Structure.TERMINAL, "Acoustic folk", prompt.text
    )


@pytest.mark.parametrize(
    ("structure", "genre", "changed"),
    [
        pytest.param(Structure.REPEATED, "Jazz", "structure", id="followed-guidance"),
        pytest.param(Structure.VERSE, "Gospel soul", "genre", id="used-latitude"),
    ],
)
def test_treatment_must_honor_choices_set_by_the_prompt_alone(
    structure: Structure, genre: str, changed: str
) -> None:
    prompt = "Genre: Jazz\nStructure: Verse only"
    brief = ProducerBrief(
        Direction(Authority.GUIDED, "Repeat the chorus"),
        Direction(Authority.DELEGATED),
        Direction(Authority.FIXED, prompt),
        Latitude.WIDE,
    )
    with pytest.raises(ValueError, match=f"fixed {changed}"):
        Treatment(brief, structure, genre, prompt)


@pytest.mark.parametrize(
    ("directive", "error"),
    [
        ("Structure: Ballad", "Unknown fixed structure"),
        ("Genre:", "fixed prompt"),
        ("Genre: Jazz\nGenre: Folk", "Jazz.*Genre: Folk"),
        ("Structure: Shared custom refrain", "authorize"),
    ],
)
def test_producer_resolves_invalid_fixed_prompt_before_proposal(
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


def test_guidance_and_wide_latitude_cannot_authorize_extra_words() -> None:
    brief = ProducerBrief(
        Direction(Authority.GUIDED, "Try a shared refrain"),
        Direction(Authority.DELEGATED),
        Direction(Authority.GUIDED, "End with Amen!"),
        Latitude.WIDE,
    )
    with pytest.raises(ValueError, match="authorize"):
        Treatment(brief, Structure.REFRAIN, "Gospel soul", "End with Amen!")


def test_an_authorized_refrain_must_close_the_song(shared_refrain: Arrangement) -> None:
    verse, refrain = shared_refrain.placements
    with pytest.raises(ValueError, match="refrain"):
        with_placements(shared_refrain, refrain, verse)


def test_an_authorized_refrain_can_only_appear_once(
    shared_refrain: Arrangement,
) -> None:
    verse, refrain = shared_refrain.placements
    with pytest.raises(ValueError, match="refrain"):
        with_placements(shared_refrain, verse, refrain, refrain)


def test_the_shared_refrain_structure_requires_the_refrain(
    shared_refrain: Arrangement,
) -> None:
    verse, _ = shared_refrain.placements
    with pytest.raises(ValueError, match="refrain"):
        with_placements(shared_refrain, verse)


def test_a_word_in_the_refrain_cannot_cover_a_gap_in_scripture(
    shared_refrain: Arrangement,
) -> None:
    verse, refrain = shared_refrain.placements
    opening = replace(verse, source=ScriptureRange("edition", 5, 6))
    ending = replace(verse, source=ScriptureRange("edition", 7, 9))

    with pytest.raises(ValueError, match="missing “sing” at word 7"):
        with_placements(shared_refrain, opening, ending, refrain)


@pytest.mark.parametrize("section", ["Verse", "Chorus"])
def test_authorized_extra_words_belong_only_in_the_refrain_section(
    shared_refrain: Arrangement, section: str
) -> None:
    verse, refrain = shared_refrain.placements
    with pytest.raises(ValueError, match="refrain"):
        with_placements(shared_refrain, verse, replace(refrain, section=section))


@pytest.mark.parametrize(
    "permission", ["", "Sing, sing!"], ids=["no-permission", "words-authorized"]
)
def test_verse_only_excludes_a_custom_refrain(
    shared_refrain: Arrangement, permission: str
) -> None:
    brief = replace(VERSE_ONLY.brief, refrain=permission)
    with pytest.raises(ValueError, match="refrain"):
        replace(shared_refrain, treatment=replace(VERSE_ONLY, brief=brief))


@pytest.fixture
def repeated_chorus(song: SongPassage, terminal: Treatment) -> Arrangement:
    brief = replace(
        terminal.brief, structure=Direction(Authority.FIXED, Structure.REPEATED)
    )
    treatment = replace(terminal, brief=brief, structure=Structure.REPEATED)
    chorus = LyricPlacement("Chorus", "Choir", ScriptureRange("edition", 5, 7))
    verse = LyricPlacement("Verse", "Lead", ScriptureRange("edition", 7, 9))
    repeat = replace(chorus, origin=ScriptureUse.REPEAT)
    return Arrangement.create(
        "1", song, ("We", "sing", "for", "joy."), (chorus, verse, repeat), treatment
    )


def test_each_repeated_chorus_keeps_its_source(repeated_chorus: Arrangement) -> None:
    assert repeated_chorus.expected_words()[-2:] == (
        ExpectedWord("We", 5, 2),
        ExpectedWord("sing", 6, 2),
    )


def test_a_repeated_chorus_cannot_be_sung_only_once(
    repeated_chorus: Arrangement,
) -> None:
    chorus, verse, _ = repeated_chorus.placements
    with pytest.raises(ValueError, match="repeated chorus"):
        with_placements(repeated_chorus, chorus, verse)


def test_an_echo_of_the_entire_chorus_still_counts_as_one_chorus(
    repeated_chorus: Arrangement,
) -> None:
    chorus, verse, _ = repeated_chorus.placements
    echo = replace(chorus, voice="Response", origin=ScriptureEcho(0))

    with pytest.raises(ValueError, match="repeated chorus"):
        with_placements(repeated_chorus, chorus, echo, verse)


def test_a_repeat_of_the_verse_cannot_count_as_a_repeat_of_the_chorus(
    repeated_chorus: Arrangement,
) -> None:
    chorus, verse, repeat = repeated_chorus.placements
    with pytest.raises(ValueError, match="repeated chorus"):
        with_placements(
            repeated_chorus, chorus, verse, replace(repeat, source=verse.source)
        )


def test_two_different_choruses_are_not_a_repeated_chorus(
    repeated_chorus: Arrangement,
) -> None:
    chorus, verse, _ = repeated_chorus.placements
    with pytest.raises(ValueError, match="repeated chorus"):
        with_placements(repeated_chorus, chorus, replace(verse, section="Chorus"))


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
        (terminal.brief.fixed_choices, "genre"),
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


def test_artist_can_return_the_same_fixed_choices_in_a_new_proposal() -> None:
    brief = ProducerBrief(
        Direction(Authority.DELEGATED),
        Direction(Authority.DELEGATED),
        Direction(Authority.FIXED, "  Genre: Acoustic folk\nKeep my tempo. "),
    )
    prompt = "\n".join(("  Genre: Acoustic folk", "Keep my tempo. "))
    treatment = Treatment(brief, Structure.TERMINAL, "Acoustic folk", prompt)
    assert treatment.prompt == "  Genre: Acoustic folk\nKeep my tempo. "
