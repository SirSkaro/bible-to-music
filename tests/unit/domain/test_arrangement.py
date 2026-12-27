from dataclasses import FrozenInstanceError, replace
from uuid import UUID

import pytest

from bible_music.domain.arrangement import (
    Arrangement,
    ArrangementRevision,
    ExpectedWord,
    LyricPlacement,
    ScriptureEcho,
    ScriptureUse,
)
from bible_music.domain.scripture import (
    PassagePlanRevision,
    ScriptureRange,
    SongPassage,
)
from tests.fixtures.arrangements import with_placements
from tests.fixtures.treatments import REPEATED_CHORUS, TERMINAL_CHORUS, VERSE_ONLY

pytestmark = [pytest.mark.unit, pytest.mark.q2]


@pytest.mark.parametrize(
    "words", [("we", "sing", "for"), ("we", "sing", "for", "great", "joy")]
)
def test_arrangement_requires_the_words_of_the_complete_song_passage(
    words: tuple[str, ...],
) -> None:
    source = ScriptureRange("edition", 5, 9)
    passage = SongPassage(PassagePlanRevision("plan", "1"), source)
    placements = (LyricPlacement("verse", "lead", source),)

    with pytest.raises(ValueError, match="one normalized word for each position"):
        Arrangement.create(
            "1",
            passage,
            words,
            placements,
            VERSE_ONLY,
        )


@pytest.fixture
def arrangement() -> Arrangement:
    song = SongPassage(
        PassagePlanRevision("plan", "1"), ScriptureRange("edition", 5, 9)
    )
    placements = (
        LyricPlacement("verse", "lead", ScriptureRange("edition", 5, 7)),
        LyricPlacement("chorus", "lead", ScriptureRange("edition", 7, 9)),
    )
    return Arrangement.reconstitute(
        "arrangement",
        "1",
        song,
        ("we", "sing", "for", "joy"),
        placements,
        TERMINAL_CHORUS,
    )


def test_new_arrangements_require_a_treatment(arrangement: Arrangement) -> None:
    with pytest.raises(ValueError, match="treatment"):
        Arrangement.create(
            "2",
            arrangement.song_passage,
            arrangement.scripture_words,
            arrangement.placements,
            None,
        )


def test_a_recorded_arrangement_cannot_reopen_without_a_treatment(
    arrangement: Arrangement,
) -> None:
    with pytest.raises(ValueError, match="treatment"):
        Arrangement.reconstitute(
            "recorded",
            "1",
            arrangement.song_passage,
            arrangement.scripture_words,
            arrangement.placements,
            None,
        )


def test_new_arrangements_get_distinct_identities(arrangement: Arrangement) -> None:
    first = Arrangement.create(
        "2",
        arrangement.song_passage,
        arrangement.scripture_words,
        arrangement.placements,
        arrangement.treatment,
    )
    second = Arrangement.create(
        "2",
        arrangement.song_passage,
        arrangement.scripture_words,
        arrangement.placements,
        arrangement.treatment,
    )

    assert first.revision.revision == "2"
    assert first.revision.arrangement_id != second.revision.arrangement_id
    assert UUID(first.revision.arrangement_id).version == 4


def test_reconstituting_an_arrangement_preserves_its_identity_and_revision(
    arrangement: Arrangement,
) -> None:
    restored = Arrangement.reconstitute(
        "stored-arrangement",
        "2",
        arrangement.song_passage,
        arrangement.scripture_words,
        arrangement.placements,
        arrangement.treatment,
    )

    assert restored.revision == ArrangementRevision("stored-arrangement", "2")


def test_arrangement_preserves_source_word_positions_and_performance_order(
    arrangement: Arrangement,
) -> None:
    verse, chorus = arrangement.placements
    arrangement = Arrangement.create(
        "1",
        arrangement.song_passage,
        arrangement.scripture_words,
        (chorus, replace(chorus, origin=ScriptureUse.REPEAT), verse),
        REPEATED_CHORUS,
    )

    assert arrangement.expected_words() == (
        ExpectedWord("for", 7, 0),
        ExpectedWord("joy", 8, 0),
        ExpectedWord("for", 7, 1),
        ExpectedWord("joy", 8, 1),
        ExpectedWord("we", 5, 2),
        ExpectedWord("sing", 6, 2),
    )


@pytest.mark.parametrize(
    "span", [("other", 5, 7), ("edition", 4, 7), ("edition", 5, 10)]
)
def test_arrangement_rejects_placements_outside_the_song_passage(
    arrangement: Arrangement, span: tuple[str, int, int]
) -> None:
    verse, chorus = arrangement.placements
    with pytest.raises(ValueError, match="inside its song passage"):
        with_placements(
            arrangement, replace(verse, source=ScriptureRange(*span)), chorus
        )


def test_arrangement_accounts_for_every_source_word(arrangement: Arrangement) -> None:
    with pytest.raises(ValueError, match="cover the complete song passage"):
        with_placements(arrangement, arrangement.placements[0])


@pytest.mark.parametrize(
    "reuse", [ScriptureUse.REPEAT, ScriptureEcho(0)], ids=["repeat", "echo"]
)
def test_singing_the_first_word_twice_cannot_cover_an_identical_second_word(
    reuse: ScriptureUse | ScriptureEcho,
) -> None:
    song = SongPassage(
        PassagePlanRevision("plan", "1"), ScriptureRange("edition", 5, 7)
    )
    first = LyricPlacement("verse", "lead", ScriptureRange("edition", 5, 6))
    placements = (first, replace(first, origin=reuse))
    with pytest.raises(ValueError, match="missing “sing” at word 7"):
        Arrangement.create("1", song, ("sing", "sing"), placements, VERSE_ONLY)


def test_first_song_reports_the_missing_word_and_its_position() -> None:
    song = SongPassage(
        PassagePlanRevision("plan", "1"), ScriptureRange("edition", 0, 4)
    )
    verse = LyricPlacement("Verse", "Lead", ScriptureRange("edition", 0, 3))

    with pytest.raises(ValueError, match="missing “joy” at word 4"):
        Arrangement.create(
            "1",
            song,
            ("we", "sing", "for", "joy"),
            (verse,),
            VERSE_ONLY,
        )


def test_arrangement_requires_authorization_before_reusing_scripture(
    arrangement: Arrangement,
) -> None:
    verse, chorus = arrangement.placements
    with pytest.raises(ValueError, match="authorized repeat"):
        with_placements(arrangement, verse, chorus, chorus)


def test_arrangement_requires_a_previous_placement_for_an_authorized_repeat(
    arrangement: Arrangement,
) -> None:
    verse, chorus = arrangement.placements
    with pytest.raises(ValueError, match="earlier placement"):
        with_placements(
            arrangement, verse, replace(chorus, origin=ScriptureUse.REPEAT), chorus
        )


def test_repeating_only_part_of_an_earlier_span_is_not_an_exact_repeat(
    arrangement: Arrangement,
) -> None:
    verse, chorus = arrangement.placements
    subspan = ScriptureRange("edition", 6, 7)
    repeat = LyricPlacement("verse", "backing", subspan, ScriptureUse.REPEAT)

    with pytest.raises(ValueError, match="earlier placement of that span"):
        with_placements(arrangement, verse, repeat, chorus)


def test_a_placement_requires_an_explicit_origin(arrangement: Arrangement) -> None:
    verse, _ = arrangement.placements
    with pytest.raises(TypeError, match="explicit Scripture origin"):
        replace(verse, origin=True)


def test_an_echo_can_quote_one_word_from_an_earlier_span(
    arrangement: Arrangement,
) -> None:
    verse, chorus = arrangement.placements
    echo = LyricPlacement(
        "verse", "backing", ScriptureRange("edition", 6, 7), ScriptureEcho(0)
    )
    arranged = with_placements(arrangement, verse, echo, chorus)
    assert arranged.expected_words()[2] == ExpectedWord("sing", 6, 1)


def test_arrangement_preserves_two_overlapping_echoes_and_their_source_words(
    arrangement: Arrangement,
) -> None:
    verse, chorus = arrangement.placements
    verse_echo = LyricPlacement(
        "verse",
        "backing",
        ScriptureRange("edition", 6, 7),
        origin=ScriptureEcho(0),
        overlaps_with=0,
    )
    chorus_echo = LyricPlacement(
        "chorus", "response", chorus.source, origin=ScriptureEcho(2), overlaps_with=2
    )

    arranged = with_placements(arrangement, verse, verse_echo, chorus, chorus_echo)

    assert arranged.placements == (verse, verse_echo, chorus, chorus_echo)
    assert arranged.expected_words() == (
        ExpectedWord("we", 5, 0),
        ExpectedWord("sing", 6, 0),
        ExpectedWord("sing", 6, 1),
        ExpectedWord("for", 7, 2),
        ExpectedWord("joy", 8, 2),
        ExpectedWord("for", 7, 3),
        ExpectedWord("joy", 8, 3),
    )


@pytest.mark.parametrize(
    ("target", "start", "stop"),
    [(-1, 7, 9), (1, 5, 7), (2, 7, 9), (0, 6, 8)],
    ids=["negative", "itself", "later-placement", "words-outside-target"],
)
def test_arrangement_requires_an_echo_to_cite_its_words_in_an_earlier_placement(
    arrangement: Arrangement, target: int, start: int, stop: int
) -> None:
    verse, chorus = arrangement.placements
    echo = LyricPlacement(
        "verse",
        "backing",
        ScriptureRange("edition", start, stop),
        origin=ScriptureEcho(target),
    )

    with pytest.raises(ValueError, match="echo needs an earlier placement"):
        with_placements(arrangement, verse, echo, chorus)


def test_arrangement_rejects_overlap_before_the_first_placement(
    arrangement: Arrangement,
) -> None:
    verse, chorus = arrangement.placements
    with pytest.raises(ValueError, match="immediately preceding placement"):
        with_placements(arrangement, replace(verse, overlaps_with=-1), chorus)


def test_an_echo_can_sing_alongside_a_different_line_than_the_one_it_quotes(
    arrangement: Arrangement,
) -> None:
    verse, chorus = arrangement.placements
    answer = replace(verse, voice="choir", origin=ScriptureEcho(0), overlaps_with=1)
    arranged = Arrangement.create(
        "1",
        arrangement.song_passage,
        arrangement.scripture_words,
        (verse, replace(chorus, section="verse"), answer),
        VERSE_ONLY,
    )

    assert arranged.lyrics.overlapping_placement(0) is None
    assert arranged.lyrics.overlapping_placement(1) == 2
    assert arranged.lyrics.overlapping_placement(2) == 1


@pytest.mark.parametrize("overlap", [0, 2], ids=["too-early", "itself"])
def test_arrangement_rejects_overlap_outside_the_immediately_preceding_placement(
    arrangement: Arrangement,
    overlap: int,
) -> None:
    verse, chorus = arrangement.placements
    echo = LyricPlacement(
        "chorus",
        "backing",
        verse.source,
        origin=ScriptureEcho(0),
        overlaps_with=overlap,
    )
    with pytest.raises(ValueError, match="immediately preceding placement"):
        with_placements(arrangement, verse, chorus, echo)


def test_arrangement_rejects_overlapping_placements_in_one_voice(
    arrangement: Arrangement,
) -> None:
    verse, chorus = arrangement.placements
    stored_voice = "Lead".lower()
    with pytest.raises(ValueError, match="placements in different voices"):
        with_placements(
            arrangement, verse, replace(chorus, voice=stored_voice, overlaps_with=0)
        )


def test_arrangement_rejects_a_third_placement_in_an_overlap_pair(
    arrangement: Arrangement,
) -> None:
    verse, chorus = arrangement.placements
    backing = LyricPlacement(
        "verse",
        "backing",
        verse.source,
        origin=ScriptureEcho(0),
        overlaps_with=0,
    )
    chorus = replace(chorus, overlaps_with=1)

    with pytest.raises(ValueError, match="placements in different voices"):
        with_placements(arrangement, verse, backing, chorus)


def test_arrangement_accepts_a_long_song_passage(arrangement: Arrangement) -> None:
    words = ("sing",) * 259 + ("well",)
    scripture = ScriptureRange("edition", 5, 265)
    arranged = Arrangement.create(
        "1",
        replace(arrangement.song_passage, scripture=scripture),
        words,
        (LyricPlacement("verse", "lead", scripture),),
        VERSE_ONLY,
    )
    assert arranged.expected_words()[-1] == ExpectedWord("well", 264, 0)


@pytest.fixture
def long_solo(arrangement: Arrangement) -> Arrangement:
    scripture = ScriptureRange("edition", 0, 260)
    placements = tuple(
        LyricPlacement("verse", "lead", ScriptureRange("edition", word, word + 1))
        for word in range(260)
    )
    return Arrangement.create(
        "1",
        replace(arrangement.song_passage, scripture=scripture),
        ("sing",) * 259 + ("well",),
        placements,
        VERSE_ONLY,
    )


def test_the_final_line_of_a_long_solo_has_no_other_voice(
    long_solo: Arrangement,
) -> None:
    assert long_solo.lyrics.overlapping_placement(259) is None


def test_arrangement_accepts_an_overlap_late_in_a_long_song_passage(
    long_solo: Arrangement,
) -> None:
    echo = LyricPlacement(
        "verse",
        "backing",
        long_solo.placements[-1].source,
        origin=ScriptureEcho(259),
        overlaps_with=259,
    )

    arranged = with_placements(long_solo, *long_solo.placements, echo)

    assert arranged.lyrics.overlapping_placement(259) == 260
    assert arranged.expected_words()[-2:] == (
        ExpectedWord("well", 259, 259),
        ExpectedWord("well", 259, 260),
    )


def test_an_arrangement_and_its_cited_values_are_immutable(
    arrangement: Arrangement,
) -> None:
    values = (
        (arrangement, "lyrics", None),
        (arrangement.lyrics, "scripture_placements", ()),
        (arrangement.lyrics, "scripture_words", ()),
        (arrangement.revision, "revision", "2"),
        (arrangement.placements[0], "voice", "backup"),
        (ScriptureEcho(0), "earlier_placement", 1),
        (arrangement.expected_words()[0], "text", "new"),
        (arrangement.song_passage, "scripture", ScriptureRange("edition", 5, 6)),
        (arrangement.song_passage.plan_revision, "revision", "2"),
    )
    for value, field, alternative in values:
        with pytest.raises(FrozenInstanceError):
            setattr(value, field, alternative)


def test_a_proposal_cannot_change_the_performance_after_validation(
    arrangement: Arrangement,
) -> None:
    placements = list(arrangement.placements)
    preview = Arrangement.create(
        "1",
        arrangement.song_passage,
        arrangement.scripture_words,
        placements,
        arrangement.treatment,
    )

    placements.clear()

    assert preview.placements == arrangement.placements


def test_reopening_an_arrangement_preserves_the_words_read_for_that_revision(
    arrangement: Arrangement,
) -> None:
    words = list(arrangement.scripture_words)
    restored = Arrangement.reconstitute(
        "approved",
        "1",
        arrangement.song_passage,
        words,
        arrangement.placements,
        arrangement.treatment,
    )

    words[-1] = "peace"

    assert restored.placement_words(1) == ("for", "joy")
