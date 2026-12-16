from dataclasses import replace
from itertools import combinations

import pytest

from bible_music.domain.arrangement import (
    Arrangement,
    ExpectedWord,
    LyricPlacement,
    ScriptureEcho,
)
from bible_music.domain.scripture import (
    PassagePlanRevision,
    ScriptureRange,
    SongPassage,
)
from bible_music.domain.take_review import (
    AuditionWindow,
    Finding,
    ObservedWord,
    ReviewOutcome,
    TimeSpan,
    TimingPrecision,
    WordTiming,
)
from tests.fixtures.arrangements import with_placements
from tests.fixtures.take_reviews import assess_words
from tests.fixtures.treatments import VERSE_ONLY

pytestmark = [pytest.mark.unit, pytest.mark.q2]


def _timed_lyrics(transcript: str) -> tuple[ObservedWord, ...]:
    return tuple(
        ObservedWord(word, WordTiming(index * 100, (index + 1) * 100))
        for index, word in enumerate(transcript.split())
    )


@pytest.fixture
def overlapping_echo_arrangement() -> Arrangement:
    source = ScriptureRange("edition", 10, 14)
    opening = ScriptureRange("edition", 10, 12)
    ending = ScriptureRange("edition", 12, 14)
    return Arrangement.create(
        "1",
        SongPassage(PassagePlanRevision("plan", "1"), source),
        ("hold", "fast", "to", "hope"),
        (
            LyricPlacement("verse", "lead", opening),
            LyricPlacement("verse", "lead", ending),
            LyricPlacement(
                "verse", "backing", opening, origin=ScriptureEcho(0), overlaps_with=1
            ),
        ),
        VERSE_ONLY,
    )


@pytest.mark.parametrize(
    "transcript",
    [
        "hold fast to hope hold fast",
        "hold fast hold to fast hope",
        "hold fast to hold fast hope",
        "hold fast hold fast to hope",
        "ＨＯＬＤ FAST to HOPE hold fast",
    ],
)
def test_review_accepts_either_order_between_overlapping_parts(
    overlapping_echo_arrangement: Arrangement, transcript: str
) -> None:
    review = assess_words(
        overlapping_echo_arrangement,
        tuple(ObservedWord(word) for word in transcript.split()),
    )
    assert (review.outcome, review.findings) == (ReviewOutcome.MATCH, ())


def test_a_placement_without_sung_words_does_not_shift_the_overlapping_voices() -> None:
    song = SongPassage(
        PassagePlanRevision("plan", "1"), ScriptureRange("edition", 10, 14)
    )
    arranged = Arrangement.create(
        "1",
        song,
        ("—", "hold", "fast", "amen"),
        (
            LyricPlacement("verse", "lead", ScriptureRange("edition", 10, 11)),
            LyricPlacement("verse", "lead", ScriptureRange("edition", 11, 13)),
            LyricPlacement(
                "verse", "choir", ScriptureRange("edition", 13, 14), overlaps_with=1
            ),
        ),
        VERSE_ONLY,
    )

    heard = (ObservedWord("hold"), ObservedWord("amen"), ObservedWord("fast"))

    assert assess_words(arranged, heard).outcome is ReviewOutcome.MATCH


def test_review_brackets_a_lead_omission_when_the_echo_sings_the_word_later(
    overlapping_echo_arrangement: Arrangement,
) -> None:
    words = (
        ObservedWord("hold", WordTiming(300, 550)),
        ObservedWord("to", WordTiming(980, 1150)),
        ObservedWord("hold", WordTiming(1050, 1350)),
        ObservedWord("hope", WordTiming(1180, 1550)),
        ObservedWord("fast", WordTiming(1400, 1750)),
    )
    review = assess_words(overlapping_echo_arrangement, words)
    assert review.outcome is ReviewOutcome.OMISSION
    assert review.findings == (
        Finding(
            (ExpectedWord("fast", 11, 0),),
            AuditionWindow(TimeSpan(300, 1150), TimingPrecision.INFERRED),
            voices=("lead",),
        ),
    )


@pytest.mark.parametrize("transcript", ["", "an unrelated transcript"])
def test_review_cannot_locate_a_difference_without_a_shared_word(
    overlapping_echo_arrangement: Arrangement, transcript: str
) -> None:
    review = assess_words(
        overlapping_echo_arrangement,
        tuple(ObservedWord(word) for word in transcript.split()),
    )
    assert (review.outcome, review.findings) == (ReviewOutcome.INCONCLUSIVE, ())


def test_one_heard_word_cannot_confirm_both_overlapping_voices(
    overlapping_echo_arrangement: Arrangement,
) -> None:
    first, _, backing = overlapping_echo_arrangement.placements
    arrangement = with_placements(
        overlapping_echo_arrangement,
        replace(first, source=overlapping_echo_arrangement.song_passage.scripture),
        replace(backing, overlaps_with=0),
    )
    words = (
        ObservedWord("hold", WordTiming(300, 550)),
        ObservedWord("fast", WordTiming(580, 900)),
        ObservedWord("to", WordTiming(980, 1150)),
        ObservedWord("hope", WordTiming(1180, 1550)),
    )
    review = assess_words(arrangement, words)
    assert review.outcome is ReviewOutcome.INCONCLUSIVE
    assert review.findings == (
        Finding(
            (
                ExpectedWord("hold", 10, 0),
                ExpectedWord("fast", 11, 0),
                ExpectedWord("hold", 10, 1),
                ExpectedWord("fast", 11, 1),
            ),
            AuditionWindow(TimeSpan(300, 1150), TimingPrecision.INFERRED),
            (0, 1),
            unresolved=True,
            voices=("lead", "backing"),
        ),
    )


def test_a_clear_solo_word_separates_two_unresolved_echoes() -> None:
    song = SongPassage(
        PassagePlanRevision("plan", "1"), ScriptureRange("edition", 0, 4)
    )
    opening = LyricPlacement("verse", "lead", ScriptureRange("edition", 0, 1))
    solo = LyricPlacement("verse", "lead", ScriptureRange("edition", 1, 2))
    ending = LyricPlacement("verse", "lead", ScriptureRange("edition", 2, 4))
    arrangement = Arrangement.create(
        "1",
        song,
        ("hold", "fast", "to", "hope"),
        (
            opening,
            replace(opening, voice="backing", origin=ScriptureEcho(0), overlaps_with=0),
            solo,
            ending,
            replace(ending, voice="backing", origin=ScriptureEcho(3), overlaps_with=3),
        ),
        VERSE_ONLY,
    )

    review = assess_words(arrangement, _timed_lyrics("hold fast to hope"))
    assert review.outcome is ReviewOutcome.INCONCLUSIVE
    opening_echo, closing_echo = review.findings
    assert opening_echo.unresolved and closing_echo.unresolved
    assert opening_echo.observed_word_indexes == (0,)
    assert closing_echo.observed_word_indexes == (2, 3)
    assert closing_echo.audition_window == AuditionWindow(
        TimeSpan(100, 400), TimingPrecision.INFERRED
    )


@pytest.mark.parametrize(
    ("lead_timing", "voices"),
    [
        pytest.param(WordTiming(1180, 1300), ("backing",), id="lead-ended-earlier"),
        pytest.param(
            WordTiming(1180, 1350), ("backing",), id="lead-ends-as-extra-starts"
        ),
        pytest.param(WordTiming(1180, 1410), (), id="lead-still-singing"),
        pytest.param(None, (), id="lead-end-unknown"),
    ],
)
def test_unplanned_lyrics_name_the_backing_context_when_timing_distinguishes_it(
    overlapping_echo_arrangement: Arrangement,
    lead_timing: WordTiming | None,
    voices: tuple[str, ...],
) -> None:
    words = (
        ObservedWord("hold", WordTiming(300, 550)),
        ObservedWord("fast", WordTiming(580, 900)),
        ObservedWord("to", WordTiming(980, 1150)),
        ObservedWord("hope", lead_timing),
        ObservedWord("hold", WordTiming(1200, 1350)),
        ObservedWord("now", WordTiming(1350, 1450)),
        ObservedWord("fast", WordTiming(1460, 1750)),
    )
    review = assess_words(overlapping_echo_arrangement, words)
    assert review.outcome is ReviewOutcome.LYRIC_DIFFERENCES
    assert review.findings == (
        Finding(
            (),
            AuditionWindow(TimeSpan(1350, 1450), TimingPrecision.PRECISE),
            (5,),
            voices=voices,
        ),
    )


@pytest.mark.parametrize(
    ("extra_timing", "lead_start", "voices"),
    [
        pytest.param(
            WordTiming(300, 400), 400, ("backing",), id="lead-starts-as-extra-ends"
        ),
        pytest.param(WordTiming(300, 400), 390, (), id="lead-already-singing"),
        pytest.param(None, 400, (), id="extra-untimed"),
    ],
)
def test_extra_words_between_backing_lyrics_need_timing_to_exclude_the_lead(
    overlapping_echo_arrangement: Arrangement,
    extra_timing: WordTiming | None,
    lead_start: int,
    voices: tuple[str, ...],
) -> None:
    heard = (
        ObservedWord("hold", WordTiming(0, 100)),
        ObservedWord("fast", WordTiming(100, 200)),
        ObservedWord("hold", WordTiming(200, 300)),
        ObservedWord("now", extra_timing),
        ObservedWord("fast", WordTiming(400, 500)),
        ObservedWord("to", WordTiming(lead_start, 600)),
        ObservedWord("hope", WordTiming(600, 700)),
    )
    review = assess_words(overlapping_echo_arrangement, heard)
    (extra,) = review.findings
    assert extra.observed_word_indexes == (3,)
    assert extra.voices == voices


def test_a_transcript_without_timestamps_keeps_the_omission_visible(
    overlapping_echo_arrangement: Arrangement,
) -> None:
    heard = tuple(ObservedWord(word) for word in "hold to hold hope fast".split())
    review = assess_words(overlapping_echo_arrangement, heard)
    assert review.outcome is ReviewOutcome.OMISSION
    assert review.findings == (
        Finding((ExpectedWord("fast", 11, 0),), None, voices=("lead",)),
    )


@pytest.mark.parametrize(
    ("heard", "extra_position", "voice"),
    [
        ("yes hold fast to hope hold fast", 0, ()),
        ("hold fast to hope hold fast yes", 6, ()),
        ("hold yes fast to hope hold fast", 1, ("lead",)),
        ("hold fast yes to hope hold fast", 2, ()),
        ("hold fast hold to hope yes fast", 5, ()),
        ("hold fast hold now fast to hope", 3, ("backing",)),
    ],
)
def test_reviewer_names_extra_lyrics_only_with_supporting_vocal_context(
    overlapping_echo_arrangement: Arrangement,
    heard: str,
    extra_position: int,
    voice: tuple[str, ...],
) -> None:
    review = assess_words(overlapping_echo_arrangement, _timed_lyrics(heard))
    assert review.outcome is ReviewOutcome.LYRIC_DIFFERENCES
    assert review.findings == (
        Finding(
            (),
            AuditionWindow(
                TimeSpan(extra_position * 100, (extra_position + 1) * 100),
                TimingPrecision.PRECISE,
            ),
            (extra_position,),
            voices=voice,
        ),
    )


def test_an_out_of_order_word_timing_still_covers_both_omission_anchors(
    overlapping_echo_arrangement: Arrangement,
) -> None:
    words = (
        ObservedWord("hold", WordTiming(950, 1150)),
        ObservedWord("to", WordTiming(700, 900)),
        ObservedWord("hold"),
        ObservedWord("hope"),
        ObservedWord("fast"),
    )
    review = assess_words(overlapping_echo_arrangement, words)
    assert review.findings == (
        Finding(
            (ExpectedWord("fast", 11, 0),),
            AuditionWindow(TimeSpan(700, 1150), TimingPrecision.INFERRED),
            voices=("lead",),
        ),
    )


def test_duplicate_observations_do_not_turn_an_inconclusive_region_into_a_match(
    overlapping_echo_arrangement: Arrangement,
) -> None:
    words = tuple(
        ObservedWord(word) for word in "hold fast to hope hold fast fast".split()
    )
    review = assess_words(overlapping_echo_arrangement, words)
    assert review.outcome is ReviewOutcome.INCONCLUSIVE
    assert review.findings == (
        Finding(
            (ExpectedWord("fast", 11, 2),),
            None,
            (5, 6),
            unresolved=True,
            voices=("backing",),
        ),
    )


@pytest.mark.parametrize(
    ("transcript", "matches"),
    [
        pytest.param(
            "start we hope sing in rest with for joy all end",
            True,
            id="both-parts-in-order",
        ),
        pytest.param(
            "start we hope sing in rest with all joy for end",
            False,
            id="backing-words-reversed",
        ),
    ],
)
def test_review_keeps_order_inside_two_separate_overlap_pairs(
    transcript: str, matches: bool
) -> None:
    song = ScriptureRange("edition", 0, 11)
    arrangement = Arrangement.create(
        "1",
        SongPassage(PassagePlanRevision("plan", "1"), song),
        (
            "start",
            "we",
            "sing",
            "in",
            "hope",
            "rest",
            "with",
            "joy",
            "for",
            "all",
            "end",
        ),
        (
            LyricPlacement("verse", "lead", ScriptureRange("edition", 0, 1)),
            LyricPlacement("verse", "lead", ScriptureRange("edition", 1, 4)),
            LyricPlacement(
                "verse", "backing", ScriptureRange("edition", 4, 5), overlaps_with=1
            ),
            LyricPlacement("verse", "lead", ScriptureRange("edition", 5, 7)),
            LyricPlacement("verse", "lead", ScriptureRange("edition", 7, 8)),
            LyricPlacement(
                "verse", "backing", ScriptureRange("edition", 8, 10), overlaps_with=4
            ),
            LyricPlacement("verse", "lead", ScriptureRange("edition", 10, 11)),
        ),
        VERSE_ONLY,
    )

    words = tuple(ObservedWord(word) for word in transcript.split())
    review = assess_words(arrangement, words)
    assert (review.outcome is ReviewOutcome.MATCH) is matches


@pytest.mark.parametrize(
    ("lead_count", "backing_count"), [(1, 3), (3, 1), (2, 2), (3, 4)]
)
def test_review_accepts_every_interleaving_for_a_declared_overlap(
    lead_count: int, backing_count: int
) -> None:
    first = ("we", "sing", "for")[:lead_count]
    second = ("joy", "with", "hope", "now")[:backing_count]
    arranged_words = ("start", *first, *second, "end")
    song = ScriptureRange("edition", 0, len(arranged_words))
    arrangement = Arrangement.create(
        "1",
        SongPassage(PassagePlanRevision("plan", "1"), song),
        arranged_words,
        (
            LyricPlacement("verse", "lead", ScriptureRange("edition", 0, 1)),
            LyricPlacement(
                "verse", "lead", ScriptureRange("edition", 1, 1 + lead_count)
            ),
            LyricPlacement(
                "verse",
                "backing",
                ScriptureRange("edition", 1 + lead_count, song.stop - 1),
                overlaps_with=1,
            ),
            LyricPlacement(
                "verse", "lead", ScriptureRange("edition", song.stop - 1, song.stop)
            ),
        ),
        VERSE_ONLY,
    )
    simultaneous = range(lead_count + backing_count)
    for lead_positions in combinations(simultaneous, lead_count):
        lead, backing = iter(first), iter(second)
        interleaved = tuple(
            next(lead) if index in lead_positions else next(backing)
            for index in simultaneous
        )
        heard = tuple(ObservedWord(word) for word in ("start", *interleaved, "end"))
        assert assess_words(arrangement, heard).outcome is ReviewOutcome.MATCH


def test_ambiguity_window_falls_back_to_heard_word_when_context_is_untimed(
    overlapping_echo_arrangement: Arrangement,
) -> None:
    words = (
        ObservedWord("hold"),
        ObservedWord("fast"),
        ObservedWord("to"),
        ObservedWord("hope"),
        ObservedWord("hold"),
        ObservedWord("fast", WordTiming(1400, 1500)),
        ObservedWord("fast", WordTiming(1500, 1650)),
        ObservedWord("amen"),
    )
    review = assess_words(overlapping_echo_arrangement, words)
    assert review.outcome is ReviewOutcome.INCONCLUSIVE
    ambiguity, extra = review.findings
    assert ambiguity == Finding(
        (ExpectedWord("fast", 11, 2),),
        AuditionWindow(TimeSpan(1400, 1650), TimingPrecision.PRECISE),
        (5, 6),
        unresolved=True,
        voices=("backing",),
    )
    assert extra == Finding((), None, (7,))


def test_complete_lead_does_not_cover_a_separate_unheard_backing_placement(
    overlapping_echo_arrangement: Arrangement,
) -> None:
    first, second, backing = overlapping_echo_arrangement.placements
    arrangement = with_placements(
        overlapping_echo_arrangement,
        replace(first, source=ScriptureRange("edition", 10, 13)),
        replace(second, source=ScriptureRange("edition", 13, 14)),
        backing,
    )
    words = (
        ObservedWord("hold", WordTiming(300, 550)),
        ObservedWord("fast", WordTiming(580, 900)),
        ObservedWord("to", WordTiming(980, 1150)),
        ObservedWord("hope", WordTiming(1180, 1550)),
    )
    review = assess_words(arrangement, words)
    assert review.outcome is ReviewOutcome.OMISSION
    assert review.findings == (
        Finding(
            (ExpectedWord("hold", 10, 2), ExpectedWord("fast", 11, 2)),
            AuditionWindow(TimeSpan(980, 1550), TimingPrecision.INFERRED),
            voices=("backing",),
        ),
    )


def test_one_timed_word_can_have_two_possible_sources_even_with_an_unheard_tail(
    overlapping_echo_arrangement: Arrangement,
) -> None:
    first, _, backing = overlapping_echo_arrangement.placements
    arrangement = with_placements(
        overlapping_echo_arrangement,
        replace(first, source=overlapping_echo_arrangement.song_passage.scripture),
        replace(backing, overlaps_with=0),
    )
    review = assess_words(arrangement, (ObservedWord("hold", WordTiming(100, 500)),))
    assert review.outcome is ReviewOutcome.INCONCLUSIVE
    lead, echo, ambiguity = review.findings
    assert ambiguity == Finding(
        (ExpectedWord("hold", 10, 0), ExpectedWord("hold", 10, 1)),
        AuditionWindow(TimeSpan(100, 500), TimingPrecision.PRECISE),
        (0,),
        unresolved=True,
        voices=("lead", "backing"),
    )
    assert lead == Finding(
        (
            ExpectedWord("fast", 11, 0),
            ExpectedWord("to", 12, 0),
            ExpectedWord("hope", 13, 0),
        ),
        None,
        voices=("lead",),
    )
    assert echo == Finding((ExpectedWord("fast", 11, 1),), None, voices=("backing",))


@pytest.mark.parametrize(
    ("hold", "to"), [(WordTiming(300, 550), None), (None, WordTiming(980, 1150))]
)
def test_one_timing_anchor_does_not_locate_a_lead_omission(
    overlapping_echo_arrangement: Arrangement,
    hold: WordTiming | None,
    to: WordTiming | None,
) -> None:
    words = (
        ObservedWord("hold", hold),
        ObservedWord("to", to),
        ObservedWord("hold", WordTiming(1050, 1350)),
        ObservedWord("hope", WordTiming(1180, 1550)),
        ObservedWord("fast", WordTiming(1400, 1750)),
    )
    review = assess_words(overlapping_echo_arrangement, words)
    assert review.findings == (
        Finding((ExpectedWord("fast", 11, 0),), None, voices=("lead",)),
    )


def test_review_can_locate_an_overlap_after_many_sequential_placements() -> None:
    prefix = 257
    song = ScriptureRange("edition", 0, prefix + 3)
    words = ("we",) * prefix + ("hold", "to", "hope")
    placements = tuple(
        LyricPlacement("verse", "lead", ScriptureRange("edition", index, index + 1))
        for index in range(prefix)
    )
    arrangement = Arrangement.create(
        "1",
        SongPassage(PassagePlanRevision("plan", "1"), song),
        words,
        (
            *placements,
            LyricPlacement(
                "verse", "lead", ScriptureRange("edition", prefix, prefix + 2)
            ),
            LyricPlacement(
                "verse",
                "backing",
                ScriptureRange("edition", prefix + 2, prefix + 3),
                overlaps_with=prefix,
            ),
        ),
        VERSE_ONLY,
    )
    heard = tuple(
        ObservedWord(word) for word in (*words[:prefix], "hold", "hope", "to")
    )
    assert assess_words(arrangement, heard).outcome is ReviewOutcome.MATCH


@pytest.fixture
def verses_around_an_echo() -> Arrangement:
    edition = "synthetic"
    song = SongPassage(PassagePlanRevision("plan", "1"), ScriptureRange(edition, 0, 12))
    return Arrangement.create(
        "1",
        song,
        tuple("we sing for joy hold fast to hope the light will shine".split()),
        (
            LyricPlacement("verse", "lead", ScriptureRange(edition, 0, 4)),
            LyricPlacement("verse", "lead", ScriptureRange(edition, 4, 6)),
            LyricPlacement("verse", "lead", ScriptureRange(edition, 6, 8)),
            LyricPlacement(
                "verse",
                "backing",
                ScriptureRange(edition, 4, 6),
                origin=ScriptureEcho(1),
                overlaps_with=2,
            ),
            LyricPlacement("verse", "lead", ScriptureRange(edition, 8, 12)),
        ),
        VERSE_ONLY,
    )


def test_producer_hears_one_located_substitution_before_an_overlapping_echo(
    verses_around_an_echo: Arrangement,
) -> None:
    heard = _timed_lyrics(
        "we sang for joy hold fast to hope hold fast the light will shine"
    )
    review = assess_words(verses_around_an_echo, heard)
    assert review.outcome is ReviewOutcome.LYRIC_DIFFERENCES
    assert review.findings == (
        Finding(
            (ExpectedWord("sing", 1, 0),),
            AuditionWindow(TimeSpan(100, 200), TimingPrecision.PRECISE),
            (1,),
            voices=("lead",),
        ),
    )


@pytest.mark.parametrize(
    ("last_verse", "expected_words", "heard_positions", "window", "outcome"),
    [
        pytest.param(
            "the lamp will shine",
            (ExpectedWord("light", 9, 4),),
            (11,),
            AuditionWindow(TimeSpan(1100, 1200), TimingPrecision.PRECISE),
            ReviewOutcome.LYRIC_DIFFERENCES,
            id="word-substitution",
        ),
        pytest.param(
            "the lamps are shining",
            (
                ExpectedWord("light", 9, 4),
                ExpectedWord("will", 10, 4),
                ExpectedWord("shine", 11, 4),
            ),
            (11, 12, 13),
            AuditionWindow(TimeSpan(1100, 1400), TimingPrecision.PRECISE),
            ReviewOutcome.LYRIC_DIFFERENCES,
            id="phrase-substitution-at-the-end",
        ),
        pytest.param(
            "the will shine",
            (ExpectedWord("light", 9, 4),),
            (),
            AuditionWindow(TimeSpan(1000, 1200), TimingPrecision.INFERRED),
            ReviewOutcome.OMISSION,
            id="omission",
        ),
        pytest.param(
            "the light will",
            (ExpectedWord("shine", 11, 4),),
            (),
            None,
            ReviewOutcome.OMISSION,
            id="omission-at-the-end",
        ),
        pytest.param(
            "the light now still will shine",
            (),
            (12, 13),
            AuditionWindow(TimeSpan(1200, 1400), TimingPrecision.PRECISE),
            ReviewOutcome.LYRIC_DIFFERENCES,
            id="extra-phrase",
        ),
    ],
)
@pytest.mark.parametrize(
    "overlap",
    [
        pytest.param("hold fast hold to fast hope", id="backing-first"),
        pytest.param("hold fast to hold hope fast", id="lead-first"),
    ],
)
def test_producer_auditions_the_same_verse_difference_after_either_vocal_order(
    verses_around_an_echo: Arrangement,
    last_verse: str,
    expected_words: tuple[ExpectedWord, ...],
    heard_positions: tuple[int, ...],
    window: AuditionWindow | None,
    outcome: ReviewOutcome,
    overlap: str,
) -> None:
    review = assess_words(
        verses_around_an_echo,
        _timed_lyrics(f"we sing for joy {overlap} {last_verse}"),
    )
    assert review.outcome is outcome
    assert review.findings == (
        Finding(expected_words, window, heard_positions, voices=("lead",)),
    )


@pytest.fixture
def solo_then_overlapping_voices() -> Arrangement:
    edition = "synthetic"
    song = SongPassage(PassagePlanRevision("plan", "1"), ScriptureRange(edition, 0, 6))
    return Arrangement.create(
        "1",
        song,
        ("we", "sing", "to", "hope", "give", "thanks"),
        (
            LyricPlacement("verse", "solo", ScriptureRange(edition, 0, 2)),
            LyricPlacement("verse", "lead", ScriptureRange(edition, 2, 4)),
            LyricPlacement(
                "verse", "backing", ScriptureRange(edition, 4, 6), overlaps_with=1
            ),
        ),
        VERSE_ONLY,
    )


def test_producer_sees_a_solo_substitution_right_before_an_intact_overlap(
    solo_then_overlapping_voices: Arrangement,
) -> None:
    heard = _timed_lyrics("we sang give to hope thanks")
    review = assess_words(solo_then_overlapping_voices, heard)
    assert review.outcome is ReviewOutcome.LYRIC_DIFFERENCES
    assert review.findings == (
        Finding(
            (ExpectedWord("sing", 1, 0),),
            AuditionWindow(TimeSpan(100, 200), TimingPrecision.PRECISE),
            (1,),
            voices=("solo",),
        ),
    )


def test_producer_sees_separate_findings_when_a_word_could_replace_either_part_at_the_join(
    solo_then_overlapping_voices: Arrangement,
) -> None:
    heard = _timed_lyrics("we sang hope give thanks")
    review = assess_words(solo_then_overlapping_voices, heard)
    assert review.outcome is ReviewOutcome.LYRIC_DIFFERENCES
    assert review.findings == (
        Finding(
            (ExpectedWord("sing", 1, 0),),
            AuditionWindow(TimeSpan(0, 300), TimingPrecision.INFERRED),
            voices=("solo",),
        ),
        Finding(
            (ExpectedWord("to", 2, 1),),
            AuditionWindow(TimeSpan(0, 300), TimingPrecision.INFERRED),
            voices=("lead",),
        ),
        Finding(
            (),
            AuditionWindow(TimeSpan(100, 200), TimingPrecision.PRECISE),
            (1,),
        ),
    )


def test_producer_sees_a_located_substitution_even_without_usable_timing(
    verses_around_an_echo: Arrangement,
) -> None:
    heard = _timed_lyrics(
        "we shout aloud joy hold fast to hope hold fast the light will shine"
    )
    heard = (*heard[:2], replace(heard[2], timing=None), *heard[3:])
    review = assess_words(verses_around_an_echo, heard)
    assert review.outcome is ReviewOutcome.LYRIC_DIFFERENCES
    assert review.findings == (
        Finding(
            (ExpectedWord("sing", 1, 0), ExpectedWord("for", 2, 0)),
            None,
            (1, 2),
            voices=("lead",),
        ),
    )


@pytest.mark.parametrize(
    ("first_verse", "finding", "outcome"),
    [
        pytest.param(
            "we for joy",
            Finding(
                (ExpectedWord("sing", 1, 0),),
                AuditionWindow(TimeSpan(0, 200), TimingPrecision.INFERRED),
                voices=("lead",),
            ),
            ReviewOutcome.OMISSION,
            id="omission",
        ),
        pytest.param(
            "we now sing for joy",
            Finding(
                (),
                AuditionWindow(TimeSpan(100, 200), TimingPrecision.PRECISE),
                (1,),
                voices=("lead",),
            ),
            ReviewOutcome.LYRIC_DIFFERENCES,
            id="extra-word",
        ),
        pytest.param(
            "I sing for joy",
            Finding(
                (ExpectedWord("we", 0, 0),),
                AuditionWindow(TimeSpan(0, 100), TimingPrecision.PRECISE),
                (0,),
                voices=("lead",),
            ),
            ReviewOutcome.LYRIC_DIFFERENCES,
            id="substitution-at-the-start",
        ),
    ],
)
def test_overlap_preserves_a_located_difference_in_the_first_verse(
    verses_around_an_echo: Arrangement,
    first_verse: str,
    finding: Finding,
    outcome: ReviewOutcome,
) -> None:
    heard = _timed_lyrics(
        f"{first_verse} hold fast to hope hold fast the light will shine"
    )
    with_overlap = assess_words(verses_around_an_echo, heard)

    placements = list(verses_around_an_echo.placements)
    placements[3] = replace(placements[3], overlaps_with=None)
    sequential = with_placements(verses_around_an_echo, *placements)
    without_overlap = assess_words(sequential, heard)

    assert (with_overlap.outcome, with_overlap.findings) == (outcome, (finding,))
    assert (without_overlap.outcome, without_overlap.findings) == (
        outcome,
        (replace(finding, voices=()),),
    )


def test_producer_sees_each_extra_phrase_in_its_own_verse(
    verses_around_an_echo: Arrangement,
) -> None:
    heard = _timed_lyrics(
        "we now all sing for joy hold fast to hope hold fast the light still will shine"
    )
    review = assess_words(verses_around_an_echo, heard)
    assert review.outcome is ReviewOutcome.LYRIC_DIFFERENCES
    assert review.findings == (
        Finding(
            (),
            AuditionWindow(TimeSpan(100, 300), TimingPrecision.PRECISE),
            (1, 2),
            voices=("lead",),
        ),
        Finding(
            (),
            AuditionWindow(TimeSpan(1400, 1500), TimingPrecision.PRECISE),
            (14,),
            voices=("lead",),
        ),
    )
