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
from tests.fixtures.treatments import TERMINAL_CHORUS, VERSE_ONLY

pytestmark = [pytest.mark.unit, pytest.mark.q2]

SONG_WORDS = ("We", "sing", "for", "joy.")
OPENING_VERSE = LyricPlacement("Verse", "Lead", ScriptureRange("edition", 5, 7))
CLOSING_CHORUS = LyricPlacement("Chorus", "Lead", ScriptureRange("edition", 7, 9))


@pytest.fixture
def song() -> SongPassage:
    return SongPassage(
        PassagePlanRevision("selected", "3"), ScriptureRange("edition", 5, 9)
    )


@pytest.fixture
def terminal_treatment() -> Treatment:
    brief = ProducerBrief(
        Direction(Authority.FIXED, "Single terminal chorus"),
        Direction(Authority.FIXED, "Acoustic folk"),
        Direction(Authority.DELEGATED),
    )
    return Treatment(
        brief, Structure.TERMINAL, "Acoustic folk", "Use a light fingerstyle guitar."
    )


def test_producer_fixes_a_single_terminal_chorus(
    song: SongPassage, terminal_treatment: Treatment
) -> None:
    approved = Arrangement.create(
        "1", song, SONG_WORDS, (OPENING_VERSE, CLOSING_CHORUS), terminal_treatment
    )
    assert approved.treatment == terminal_treatment
    assert approved.placement_words(1) == ("for", "joy.")


@pytest.mark.parametrize(
    "placements",
    [
        pytest.param((CLOSING_CHORUS, OPENING_VERSE), id="chorus-before-verse"),
        pytest.param(
            (
                OPENING_VERSE,
                CLOSING_CHORUS,
                replace(CLOSING_CHORUS, origin=ScriptureUse.REPEAT),
            ),
            id="chorus-sung-twice",
        ),
    ],
)
def test_a_terminal_chorus_must_appear_once_at_the_end(
    song: SongPassage,
    terminal_treatment: Treatment,
    placements: tuple[LyricPlacement, ...],
) -> None:
    with pytest.raises(ValueError, match="single chorus at the end"):
        Arrangement.create("1", song, SONG_WORDS, placements, terminal_treatment)


@pytest.fixture
def shared_refrain(song: SongPassage, terminal_treatment: Treatment) -> Arrangement:
    brief = replace(
        terminal_treatment.brief,
        structure=Direction(Authority.FIXED, "Shared custom refrain"),
        refrain="Sing, sing!",
    )
    treatment = replace(terminal_treatment, brief=brief, structure=Structure.REFRAIN)
    verse = LyricPlacement("Verse", "lead", song.scripture)
    refrain = RefrainPlacement("Refrain", "all", " ".join(("Sing,", "sing!")))

    return Arrangement.reconstitute(
        "approved",
        "2",
        song,
        SONG_WORDS,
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
    "unauthorized",
    [
        pytest.param("Good!", id="different-words"),
        pytest.param("Sing, sing! Again!", id="extra-word"),
        pytest.param("Sing, sing! ", id="extra-space"),
    ],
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
    terminal_treatment: Treatment, prompt: str, choice: str
) -> None:
    with pytest.raises(ValueError, match=f"fixed {choice}.*fixed prompt"):
        replace(terminal_treatment.brief, prompt=Direction(Authority.FIXED, prompt))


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
    terminal_treatment: Treatment,
) -> None:
    prompt = Direction(
        Authority.FIXED, "  Genre : acoustic FOLK\nStructure: single terminal chorus"
    )
    brief = replace(terminal_treatment.brief, prompt=prompt)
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
    terminal_treatment: Treatment, choice: str, substitute: str
) -> None:
    prompt = "  Use a guitar.\n"
    brief = replace(
        terminal_treatment.brief,
        prompt=Direction(Authority.FIXED, prompt),
        latitude=Latitude.WIDE,
    )
    treatment = replace(terminal_treatment, brief=brief, prompt=prompt)
    with pytest.raises(ValueError, match=f"fixed {choice}"):
        replace(treatment, **{choice: substitute})


@pytest.mark.parametrize(
    ("choice", "invalid"),
    [
        pytest.param("genre", "  ", id="blank-genre"),
        pytest.param("prompt", "", id="missing-prompt"),
    ],
)
def test_delegation_still_requires_a_complete_treatment(
    choice: str, invalid: str
) -> None:
    delegated = Direction(Authority.DELEGATED)
    brief = ProducerBrief(delegated, delegated, delegated, Latitude.WIDE)
    treatment = Treatment(brief, Structure.VERSE, "Acoustic folk", "Use a guitar.")
    with pytest.raises(ValueError, match="both a genre and a prompt"):
        replace(treatment, **{choice: invalid})


@pytest.mark.parametrize(
    ("structure", "prompt"),
    [
        pytest.param(
            Direction(Authority.DELEGATED),
            Direction(Authority.DELEGATED),
            id="delegated",
        ),
        pytest.param(
            Direction(Authority.GUIDED, "Try a shared refrain"),
            Direction(Authority.GUIDED, "End with Amen!"),
            id="guided",
        ),
    ],
)
def test_wide_latitude_cannot_authorize_extra_words(
    structure: Direction, prompt: Direction
) -> None:
    brief = ProducerBrief(
        structure, Direction(Authority.DELEGATED), prompt, Latitude.WIDE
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
def repeated_chorus(song: SongPassage, terminal_treatment: Treatment) -> Arrangement:
    brief = replace(
        terminal_treatment.brief,
        structure=Direction(Authority.FIXED, Structure.REPEATED),
    )
    treatment = replace(terminal_treatment, brief=brief, structure=Structure.REPEATED)
    chorus = LyricPlacement("Chorus", "Choir", ScriptureRange("edition", 5, 7))
    verse = LyricPlacement("Verse", "Lead", ScriptureRange("edition", 7, 9))
    repeat = replace(chorus, origin=ScriptureUse.REPEAT)
    return Arrangement.create("1", song, SONG_WORDS, (chorus, verse, repeat), treatment)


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
    song: SongPassage, terminal_treatment: Treatment, section: str
) -> None:
    brief = replace(
        terminal_treatment.brief, structure=Direction(Authority.FIXED, "Verse only")
    )
    treatment = replace(terminal_treatment, brief=brief, structure=Structure.VERSE)
    verse = LyricPlacement(section, "Lead", song.scripture)
    with pytest.raises(ValueError, match="section"):
        Arrangement.create("1", song, SONG_WORDS, (verse,), treatment)


@pytest.mark.parametrize(
    ("verse_stop", "missing"),
    [
        pytest.param(6, "missing “sing” at word 7", id="two-missing-words"),
        pytest.param(7, "missing “for” at word 8", id="one-missing-word"),
    ],
)
def test_a_gap_identifies_the_first_omitted_source_word(
    song: SongPassage, terminal_treatment: Treatment, verse_stop: int, missing: str
) -> None:
    verse = LyricPlacement("Verse", "Lead", ScriptureRange("edition", 5, verse_stop))
    chorus = LyricPlacement("Chorus", "Choir", ScriptureRange("edition", 8, 9))
    with pytest.raises(ValueError, match=missing):
        Arrangement.create("1", song, SONG_WORDS, (verse, chorus), terminal_treatment)


def test_terminal_chorus_can_include_an_overlapping_echo(
    song: SongPassage, terminal_treatment: Treatment
) -> None:
    echo = LyricPlacement(
        "Chorus",
        "Choir",
        ScriptureRange("edition", 8, 9),
        ScriptureEcho(1),
        overlaps_with=1,
    )
    arrangement = Arrangement.create(
        "1", song, SONG_WORDS, (OPENING_VERSE, CLOSING_CHORUS, echo), terminal_treatment
    )
    assert arrangement.expected_words()[-1] == ExpectedWord("joy", 8, 2)


@pytest.mark.parametrize(
    "placements",
    [
        pytest.param(
            (
                CLOSING_CHORUS,
                OPENING_VERSE,
                LyricPlacement(
                    "Chorus", "Choir", ScriptureRange("edition", 5, 6), ScriptureEcho(1)
                ),
            ),
            id="verse-echo-after-verse",
        ),
        pytest.param(
            (
                CLOSING_CHORUS,
                OPENING_VERSE,
                LyricPlacement(
                    "Chorus", "Choir", ScriptureRange("edition", 7, 8), ScriptureEcho(0)
                ),
            ),
            id="chorus-echo-after-verse",
        ),
        pytest.param(
            (
                OPENING_VERSE,
                CLOSING_CHORUS,
                LyricPlacement(
                    "Chorus", "Choir", OPENING_VERSE.source, ScriptureEcho(0)
                ),
            ),
            id="verse-echo-after-chorus",
        ),
    ],
)
def test_a_chorus_echo_must_quote_a_chorus_and_follow_a_chorus(
    song: SongPassage,
    terminal_treatment: Treatment,
    placements: tuple[LyricPlacement, ...],
) -> None:
    with pytest.raises(ValueError, match="chorus"):
        Arrangement.create("1", song, SONG_WORDS, placements, terminal_treatment)


@pytest.mark.parametrize(
    ("value", "attribute"),
    [
        pytest.param(TERMINAL_CHORUS, "genre", id="treatment"),
        pytest.param(TERMINAL_CHORUS.brief, "refrain", id="producer-brief"),
        pytest.param(TERMINAL_CHORUS.brief.fixed_choices, "genre", id="fixed-choices"),
        pytest.param(TERMINAL_CHORUS.brief.prompt, "text", id="prompt-direction"),
        pytest.param(
            ArtistProposal(
                Structure.TERMINAL,
                "Acoustic folk",
                "Quiet",
                (OPENING_VERSE, CLOSING_CHORUS),
            ),
            "prompt",
            id="artist-proposal",
        ),
        pytest.param(
            RefrainPlacement("Refrain", "Choir", "Sing"), "text", id="custom-refrain"
        ),
    ],
)
def test_proposal_and_recorded_directions_are_immutable(
    value: object, attribute: str
) -> None:
    with pytest.raises(FrozenInstanceError):
        setattr(value, attribute, "Changed")


@pytest.mark.parametrize("refrain", ["", "   ", "!!"])
def test_a_refrain_needs_explicit_words_even_when_the_structure_is_fixed(
    terminal_treatment: Treatment, refrain: str
) -> None:
    with pytest.raises(ValueError, match="authorize"):
        replace(
            terminal_treatment.brief,
            structure=Direction(Authority.FIXED, Structure.REFRAIN),
            refrain=refrain,
        )


@pytest.mark.parametrize("voice", ["", "  "])
def test_placements_need_a_named_voice(
    song: SongPassage, terminal_treatment: Treatment, voice: str
) -> None:
    chorus = LyricPlacement("Chorus", voice, song.scripture)
    with pytest.raises(ValueError, match="voice"):
        Arrangement.create("1", song, SONG_WORDS, (chorus,), terminal_treatment)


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
    song: SongPassage,
    terminal_treatment: Treatment,
    printed: str,
    lyrics: tuple[str, ...],
) -> None:
    display = ("We", "sing", printed, "today.")
    chorus = LyricPlacement("Chorus", "Lead", song.scripture)
    arranged = Arrangement.create("1", song, display, (chorus,), terminal_treatment)

    assert arranged.placement_words(0) == display
    assert arranged.expected_words() == (
        ExpectedWord("We", 5, 0),
        ExpectedWord("sing", 6, 0),
        *(ExpectedWord(lyric, 7, 0) for lyric in lyrics),
        ExpectedWord("today", 8, 0),
    )


def test_three_placements_of_the_same_repeated_chorus_are_authorized(
    repeated_chorus: Arrangement,
) -> None:
    chorus, verse, repeat = repeated_chorus.placements
    final_repeat = replace(repeat, source=ScriptureRange("edition", 5, 7))
    arrangement = with_placements(repeated_chorus, chorus, verse, repeat, final_repeat)
    assert arrangement.expected_words()[-2:] == (
        ExpectedWord("We", 5, 3),
        ExpectedWord("sing", 6, 3),
    )


def test_artist_can_return_the_same_fixed_choices_in_a_new_proposal() -> None:
    brief = ProducerBrief(
        Direction(Authority.DELEGATED),
        Direction(Authority.DELEGATED),
        Direction(Authority.FIXED, "  Genre: Acoustic folk\nKeep my tempo. "),
    )
    prompt = "\n".join(("  Genre: Acoustic folk", "Keep my tempo. "))
    treatment = Treatment(brief, Structure.TERMINAL, "Acoustic folk", prompt)
    assert treatment.prompt == "  Genre: Acoustic folk\nKeep my tempo. "
