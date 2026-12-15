from dataclasses import FrozenInstanceError, replace
from datetime import UTC, datetime, timedelta, timezone
from itertools import combinations
from typing import cast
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
from bible_music.domain.take import AudioRevision, AudioRevisionRef, Take
from bible_music.domain.take_review import (
    AuditionWindow,
    EvidenceSource,
    Finding,
    ListenerObservation,
    ObservedWord,
    ReviewOutcome,
    TakeReview,
    TimeSpan,
    TimingPrecision,
    WordTiming,
    assess_lyrics,
)
from tests.fixtures.arrangements import with_placements
from tests.fixtures.treatments import REPEATED_CHORUS, VERSE_ONLY

pytestmark = [pytest.mark.unit, pytest.mark.q2]


@pytest.fixture
def repeated_chorus_arrangement() -> Arrangement:
    source = ScriptureRange("edition", 10, 16)
    chorus = ScriptureRange("edition", 14, 16)
    return Arrangement.reconstitute(
        "arrangement",
        "1",
        SongPassage(PassagePlanRevision("plan", "1"), source),
        ("we", "sing", "with", "joy", "give", "thanks"),
        (
            LyricPlacement("verse", "lead", ScriptureRange("edition", 10, 14)),
            LyricPlacement("chorus", "lead", chorus),
            LyricPlacement("chorus", "lead", chorus, origin=ScriptureUse.REPEAT),
        ),
        REPEATED_CHORUS,
    )


def test_lyric_assessment_can_use_recorded_words_without_creating_a_review(
    repeated_chorus_arrangement: Arrangement,
) -> None:
    words = tuple(
        ObservedWord(word)
        for word in ("we", "sing", "joy", "give", "thanks", "give", "thanks")
    )

    assert assess_lyrics(repeated_chorus_arrangement.expected_words(), words) == (
        ReviewOutcome.OMISSION,
        (Finding((ExpectedWord("with", 12, 0),), None),),
    )


def test_take_review_locates_a_missing_lead_word_and_accepts_the_repeated_chorus(
    repeated_chorus_arrangement: Arrangement,
) -> None:
    arrangement = repeated_chorus_arrangement
    take = Take.create(arrangement.revision, "f" * 64)
    observation = ListenerObservation(
        take.original_audio.ref,
        "synthetic listener",
        EvidenceSource.FULL_MIX,
        (
            ObservedWord("we", WordTiming(0, 200)),
            ObservedWord("sing", WordTiming(220, 560)),
            ObservedWord("joy", WordTiming(790, 1100)),
            ObservedWord("give"),
            ObservedWord("thanks"),
            ObservedWord("give"),
            ObservedWord("thanks"),
        ),
    )

    review = TakeReview.create(take, arrangement, observation)

    assert review.audio_revision == take.original_audio.ref
    assert review.arrangement_revision == arrangement.revision
    assert review.observation == observation
    assert review.outcome is ReviewOutcome.OMISSION
    assert review.findings == (
        Finding(
            (ExpectedWord("with", 12, 0),),
            AuditionWindow(TimeSpan(220, 1100), TimingPrecision.INFERRED),
        ),
    )


def test_a_repair_gets_its_own_review_against_the_same_arrangement(
    repeated_chorus_arrangement: Arrangement,
) -> None:
    arrangement = repeated_chorus_arrangement
    take = Take.create(arrangement.revision, "a" * 64)
    repaired = take.record_repair(take.original_audio.ref, "b" * 64, 3000, ())
    revision = repaired.revisions[-1].ref
    observation = ListenerObservation(
        revision,
        "recorded listener",
        EvidenceSource.FULL_MIX,
        tuple(
            ObservedWord(word)
            for word in (
                "we",
                "sing",
                "with",
                "joy",
                "give",
                "thanks",
                "give",
                "thanks",
            )
        ),
    )

    review = TakeReview.create(repaired, arrangement, observation)

    assert review.audio_revision == revision
    assert review.arrangement_revision == arrangement.revision
    assert review.outcome is ReviewOutcome.MATCH


def test_review_compares_lyric_spelling_and_preserves_the_omission_evidence() -> None:
    verse = ScriptureRange("edition", 10, 14)
    arrangement = Arrangement.reconstitute(
        "arrangement",
        "1",
        SongPassage(PassagePlanRevision("plan", "1"), verse),
        ("the", "Lord’s", "Great", "glory"),
        (LyricPlacement("Verse", "lead", verse),),
        VERSE_ONLY,
    )
    words = (
        ObservedWord("ＴＨＥ", WordTiming(0, 200)),
        ObservedWord("lord's", WordTiming(220, 560)),
        ObservedWord("GLORY", WordTiming(790, 1100)),
    )

    review = assess_words(arrangement, words)

    assert review.outcome is ReviewOutcome.OMISSION
    assert review.observation.words == words
    assert review.findings == (
        Finding(
            (ExpectedWord("Great", 12, 0),),
            AuditionWindow(TimeSpan(220, 1100), TimingPrecision.INFERRED),
        ),
    )


def test_review_locates_a_substitution_and_extra_lyrics_between_choruses(
    repeated_chorus_arrangement: Arrangement,
) -> None:
    heard = (
        ObservedWord("we"),
        ObservedWord("sing"),
        ObservedWord("in", WordTiming(570, 760, TimingPrecision.APPROXIMATE)),
        ObservedWord("joy"),
        ObservedWord("give"),
        ObservedWord("thanks"),
        ObservedWord("lift", WordTiming(1500, 1620)),
        ObservedWord("your", WordTiming(1620, 1750, TimingPrecision.APPROXIMATE)),
        ObservedWord("voice", WordTiming(1750, 1910)),
        ObservedWord("give"),
        ObservedWord("thanks"),
    )

    review = assess_words(repeated_chorus_arrangement, heard)

    assert review.outcome is ReviewOutcome.LYRIC_DIFFERENCES
    assert review.findings == (
        Finding(
            (ExpectedWord("with", 12, 0),),
            AuditionWindow(TimeSpan(570, 760), TimingPrecision.APPROXIMATE),
            (2,),
        ),
        Finding(
            (),
            AuditionWindow(TimeSpan(1500, 1910), TimingPrecision.APPROXIMATE),
            (6, 7, 8),
        ),
    )


def arrangement_with(words: tuple[str, ...]) -> Arrangement:
    source = ScriptureRange("edition", 300, 300 + len(words))
    return Arrangement.reconstitute(
        "arrangement",
        "1",
        SongPassage(PassagePlanRevision("plan", "1"), source),
        words,
        (LyricPlacement("verse", "lead", source),),
        VERSE_ONLY,
    )


@pytest.fixture
def arrangement() -> Arrangement:
    return arrangement_with(("we", "sing", "softly"))


def assess_words(
    arrangement: Arrangement, words: tuple[ObservedWord, ...]
) -> TakeReview:
    take = Take.create(arrangement.revision, "f" * 64)
    observation = ListenerObservation(
        take.original_audio.ref, "listener", EvidenceSource.FULL_MIX, words
    )
    return TakeReview.create(take, arrangement, observation)


def test_review_accepts_both_placements_of_a_repeated_chorus(
    repeated_chorus_arrangement: Arrangement,
) -> None:
    heard = ("we", "sing", "with", "joy", "give", "thanks", "give", "thanks")
    review = assess_words(
        repeated_chorus_arrangement, tuple(ObservedWord(word) for word in heard)
    )
    assert (review.outcome, review.findings) == (
        ReviewOutcome.MATCH,
        (),
    )


def test_new_reviews_receive_distinct_identities_for_the_same_evidence(
    arrangement: Arrangement,
) -> None:
    take = Take.create(arrangement.revision, "f" * 64)
    observation = ListenerObservation(
        take.original_audio.ref, "listener", EvidenceSource.FULL_MIX, ()
    )

    first = TakeReview.create(take, arrangement, observation)
    second = TakeReview.create(take, arrangement, observation)

    assert UUID(first.review_id).version == 4
    assert first.review_id != second.review_id


def test_new_reviews_record_when_the_assessment_was_created(
    arrangement: Arrangement,
) -> None:
    before = datetime.now(UTC)

    review = assess_words(arrangement, (ObservedWord("we"),))

    assert before <= review.created_at <= datetime.now(UTC)
    assert review.created_at.utcoffset() == timedelta(0)


@pytest.mark.parametrize(
    "created_at",
    [
        None,
        datetime(2026, 1, 1, tzinfo=UTC).replace(tzinfo=None),
        datetime(2026, 1, 1, tzinfo=timezone(timedelta(hours=-7))),
    ],
)
def test_a_recorded_review_requires_a_utc_creation_date(
    arrangement: Arrangement, created_at: datetime | None
) -> None:
    observation = ListenerObservation(
        AudioRevisionRef("take", "original"), "listener", EvidenceSource.FULL_MIX, ()
    )

    with pytest.raises(ValueError, match="creation date must be in UTC"):
        TakeReview.reconstitute(
            "review",
            arrangement.revision,
            observation,
            ReviewOutcome.INCONCLUSIVE,
            (),
            created_at=cast("datetime", created_at),
        )


@pytest.mark.parametrize(
    ("outcome", "findings"),
    [
        (ReviewOutcome.OMISSION, ()),
        (ReviewOutcome.LYRIC_DIFFERENCES, ()),
        (ReviewOutcome.MATCH, (Finding((ExpectedWord("sing", 301, 0),), None),)),
        (
            ReviewOutcome.LYRIC_DIFFERENCES,
            (Finding((ExpectedWord("sing", 301, 0),), None),),
        ),
    ],
)
def test_a_stored_review_requires_findings_consistent_with_its_outcome(
    arrangement: Arrangement, outcome: ReviewOutcome, findings: tuple[Finding, ...]
) -> None:
    observation = ListenerObservation(
        AudioRevisionRef("take", "original"), "listener", EvidenceSource.FULL_MIX, ()
    )

    with pytest.raises(ValueError, match="findings must agree with the outcome"):
        TakeReview.reconstitute(
            "review",
            arrangement.revision,
            observation,
            outcome,
            findings,
            created_at=datetime(2026, 1, 1, tzinfo=UTC),
        )


@pytest.mark.parametrize(
    ("heard", "expected"),
    [
        (("they", "speak", "loudly"), ("we", "sing", "softly")),
        (("sing",), ("sing", "sing")),
        ((), ("we", "sing", "softly")),
    ],
)
def test_review_is_inconclusive_without_an_unambiguous_match(
    heard: tuple[str, ...], expected: tuple[str, ...]
) -> None:
    arrangement = arrangement_with(expected)
    review = assess_words(arrangement, tuple(ObservedWord(word) for word in heard))
    assert (review.outcome, review.findings) == (ReviewOutcome.INCONCLUSIVE, ())


def test_review_retains_a_certain_substitution_beside_an_unresolved_region() -> None:
    arrangement = arrangement_with(("we", "sing", "with", "joy", "joy", "today"))
    heard = (
        ObservedWord("we"),
        ObservedWord("speak", WordTiming(20, 35)),
        ObservedWord("with"),
        ObservedWord("joy"),
        ObservedWord("today"),
    )

    review = assess_words(arrangement, heard)

    assert review.outcome is ReviewOutcome.INCONCLUSIVE
    assert len(review.findings) == 2
    certain, unresolved = review.findings
    assert certain == Finding(
        (ExpectedWord("sing", 301, 0),),
        AuditionWindow(TimeSpan(20, 35), TimingPrecision.PRECISE),
        (1,),
    )
    assert unresolved.unresolved
    assert unresolved.expected_words == (
        ExpectedWord("joy", 303, 0),
        ExpectedWord("joy", 304, 0),
    )
    assert unresolved.observed_word_indexes == (3,)
    assert unresolved.audition_window is None


def test_review_keeps_an_unresolved_region_at_the_start_of_the_take() -> None:
    arrangement = arrangement_with(("joy", "joy", "today", "we", "sing"))
    heard = tuple(ObservedWord(word) for word in ("joy", "today", "we", "speak"))

    review = assess_words(arrangement, heard)

    assert review.outcome is ReviewOutcome.INCONCLUSIVE
    assert review.findings == (
        Finding(
            (ExpectedWord("joy", 300, 0), ExpectedWord("joy", 301, 0)),
            None,
            (0,),
            unresolved=True,
        ),
        Finding((ExpectedWord("sing", 304, 0),), None, (3,)),
    )


def test_review_cannot_locate_an_omission_between_identical_words_late_in_a_take() -> (
    None
):
    source = ScriptureRange("edition", 10, 16)
    arrangement = Arrangement.reconstitute(
        "arrangement",
        "1",
        SongPassage(PassagePlanRevision("plan", "1"), source),
        ("we", "sing", "with", "joy", "joy", "today"),
        (LyricPlacement("verse", "lead", source),),
        VERSE_ONLY,
    )
    heard = tuple(ObservedWord(word) for word in ("we", "sing", "with", "joy", "today"))

    review = assess_words(arrangement, heard)

    assert review.outcome is ReviewOutcome.INCONCLUSIVE
    assert review.findings == (
        Finding(
            (ExpectedWord("joy", 13, 0), ExpectedWord("joy", 14, 0)),
            None,
            (3,),
            unresolved=True,
        ),
    )


@pytest.mark.parametrize(
    ("observed", "omission"),
    [
        ((("sing", (0, 10)), ("softly", (15, 20))), "we"),
        ((("sing", (15, 20)), ("softly", (0, 10))), "we"),
        ((("we", (0, 10)), ("sing", (15, 20))), "softly"),
        ((("we", None), ("softly", (15, 20))), "sing"),
        ((("we", (0, 10)), ("softly", None)), "sing"),
        ((("we", (0, 16)), ("softly", (15, 20))), "sing"),
    ],
)
def test_review_preserves_an_omission_without_usable_neighbor_timing(
    arrangement: Arrangement,
    observed: tuple[tuple[str, tuple[int, int] | None], ...],
    omission: str,
) -> None:
    heard = tuple(
        ObservedWord(word, WordTiming(*timing) if timing else None)
        for word, timing in observed
    )
    review = assess_words(arrangement, heard)
    assert review.outcome is ReviewOutcome.OMISSION
    assert review.findings[0].expected_words[0].text == omission
    assert review.findings[0].audition_window is None


def test_review_can_infer_a_phrase_window_when_the_observed_intervals_touch(
    arrangement: Arrangement,
) -> None:
    review = assess_words(
        arrangement,
        (
            ObservedWord("we", WordTiming(0, 10)),
            ObservedWord("softly", WordTiming(10, 20)),
        ),
    )
    assert review.findings[0].audition_window == AuditionWindow(
        TimeSpan(0, 20), TimingPrecision.INFERRED
    )


def test_review_groups_an_omitted_phrase_and_keeps_an_untimed_omission() -> None:
    arrangement = arrangement_with(("we", "will", "sing", "with", "great", "joy"))
    heard = (
        ObservedWord("we", WordTiming(20, 180)),
        ObservedWord("sing", WordTiming(220, 560)),
        ObservedWord("joy"),
    )

    review = assess_words(arrangement, heard)

    assert review.outcome is ReviewOutcome.OMISSION
    assert review.findings == (
        Finding(
            (ExpectedWord("will", 301, 0),),
            AuditionWindow(TimeSpan(20, 560), TimingPrecision.INFERRED),
        ),
        Finding(
            (ExpectedWord("with", 303, 0), ExpectedWord("great", 304, 0)),
            None,
        ),
    )


def test_an_omission_can_span_two_lyric_placements(
    repeated_chorus_arrangement: Arrangement,
) -> None:
    heard = (
        ObservedWord("we"),
        ObservedWord("sing"),
        ObservedWord("with", WordTiming(500, 750)),
        ObservedWord("thanks", WordTiming(790, 1100)),
        ObservedWord("give"),
        ObservedWord("thanks"),
    )

    review = assess_words(repeated_chorus_arrangement, heard)

    assert review.findings == (
        Finding(
            (ExpectedWord("joy", 13, 0), ExpectedWord("give", 14, 1)),
            AuditionWindow(TimeSpan(500, 1100), TimingPrecision.INFERRED),
        ),
    )


def test_review_is_inconclusive_if_it_cannot_locate_a_missing_chorus(
    repeated_chorus_arrangement: Arrangement,
) -> None:
    heard = tuple(
        ObservedWord(word) for word in ("we", "sing", "joy", "give", "thanks")
    )

    review = assess_words(repeated_chorus_arrangement, heard)

    assert review.outcome is ReviewOutcome.INCONCLUSIVE
    assert review.findings == (
        Finding((ExpectedWord("with", 12, 0),), None),
        Finding(
            (
                ExpectedWord("give", 14, 1),
                ExpectedWord("thanks", 15, 1),
                ExpectedWord("give", 14, 2),
                ExpectedWord("thanks", 15, 2),
            ),
            None,
            (3, 4),
            unresolved=True,
        ),
    )


def test_review_cannot_locate_an_extra_copy_of_an_identical_chorus(
    repeated_chorus_arrangement: Arrangement,
) -> None:
    heard = tuple(
        ObservedWord(word)
        for word in (
            "we",
            "sing",
            "with",
            "joy",
            "give",
            "thanks",
            "give",
            "thanks",
            "give",
            "thanks",
        )
    )

    review = assess_words(repeated_chorus_arrangement, heard)

    assert review.outcome is ReviewOutcome.INCONCLUSIVE
    assert review.findings == (
        Finding(
            (
                ExpectedWord("give", 14, 1),
                ExpectedWord("thanks", 15, 1),
                ExpectedWord("give", 14, 2),
                ExpectedWord("thanks", 15, 2),
            ),
            None,
            (4, 5, 6, 7, 8, 9),
            unresolved=True,
        ),
    )


@pytest.mark.parametrize("second_timing", [None, WordTiming(9, 20)])
def test_extra_lyrics_stay_visible_without_a_usable_heard_window(
    arrangement: Arrangement, second_timing: WordTiming | None
) -> None:
    review = assess_words(
        arrangement,
        (
            ObservedWord("we"),
            ObservedWord("sing"),
            ObservedWord("softly"),
            ObservedWord("oh", WordTiming(5, 10)),
            ObservedWord("yeah", second_timing),
        ),
    )

    assert review.outcome is ReviewOutcome.LYRIC_DIFFERENCES
    assert review.findings == (Finding((), None, (3, 4)),)


def test_review_can_audition_extra_lyrics_before_an_omission(
    arrangement: Arrangement,
) -> None:
    review = assess_words(
        arrangement,
        (
            ObservedWord("oh", WordTiming(0, 5)),
            ObservedWord("hey", WordTiming(10, 15)),
            ObservedWord("we"),
            ObservedWord("sing"),
        ),
    )

    assert review.findings == (
        Finding((), AuditionWindow(TimeSpan(0, 15), TimingPrecision.PRECISE), (0, 1)),
        Finding((ExpectedWord("softly", 302, 0),), None),
    )


def test_review_reports_omitted_and_substituted_lyrics_together() -> None:
    review = assess_words(
        arrangement_with(("we", "will", "sing", "softly", "today")),
        tuple(ObservedWord(word) for word in ("we", "sing", "loudly", "today")),
    )

    assert review.outcome is ReviewOutcome.LYRIC_DIFFERENCES
    assert review.findings == (
        Finding((ExpectedWord("will", 301, 0),), None),
        Finding((ExpectedWord("softly", 303, 0),), None, (2,)),
    )


def test_a_finding_requires_arranged_or_observed_words() -> None:
    with pytest.raises(ValueError, match="needs arranged or observed words"):
        Finding((), None)


@pytest.mark.parametrize(
    ("expected", "heard"),
    [
        ((), (0,)),
        ((ExpectedWord("joy", 301, 0),), ()),
    ],
)
def test_an_unresolved_region_requires_both_arranged_and_heard_words(
    expected: tuple[ExpectedWord, ...], heard: tuple[int, ...]
) -> None:
    with pytest.raises(ValueError, match="needs arranged and observed words"):
        Finding(expected, None, heard, unresolved=True)


@pytest.mark.parametrize("indexes", [(0, 0), (1, 0), (0, 2)])
def test_a_finding_refers_to_consecutive_heard_words(indexes: tuple[int, ...]) -> None:
    with pytest.raises(ValueError, match="observed words must be contiguous"):
        Finding((), None, indexes)


@pytest.mark.parametrize("index", [-1, 1, 4])
def test_a_saved_finding_refers_to_a_word_in_its_review_observation(
    arrangement: Arrangement, index: int
) -> None:
    observation = ListenerObservation(
        AudioRevisionRef("take", "original"),
        "listener",
        EvidenceSource.FULL_MIX,
        (ObservedWord("we"),),
    )

    with pytest.raises(ValueError, match="words in the review observation"):
        TakeReview.reconstitute(
            "review",
            arrangement.revision,
            observation,
            ReviewOutcome.LYRIC_DIFFERENCES,
            (Finding((), None, (index,)),),
            created_at=datetime(2026, 1, 1, tzinfo=UTC),
        )


@pytest.mark.parametrize("bounds", [(-1, 1), (1, 1), (2, 1)])
def test_word_timing_requires_a_positive_interval_from_a_nonnegative_start(
    bounds: tuple[int, int],
) -> None:
    with pytest.raises(ValueError, match="ordered nonnegative bounds"):
        WordTiming(*bounds)


def test_listener_timing_requires_a_precision() -> None:
    with pytest.raises(ValueError, match="timing precision"):
        WordTiming(0, 100, None)


def test_a_bare_interval_cannot_stand_in_for_listener_evidence() -> None:
    with pytest.raises(ValueError, match="bounds and precision"):
        ObservedWord("joy", TimeSpan(0, 100))


def test_review_rejects_an_observation_for_a_different_audio_revision(
    arrangement: Arrangement,
) -> None:
    take = Take.create(arrangement.revision, "f" * 64)
    observation = ListenerObservation(
        replace(take.original_audio.ref, revision="repair"),
        "listener",
        EvidenceSource.ISOLATED_VOCAL,
        (),
    )
    with pytest.raises(ValueError, match="different audio revision"):
        TakeReview.create(take, arrangement, observation)


def test_review_rejects_a_different_arrangement_revision(
    arrangement: Arrangement,
) -> None:
    take = Take(
        ArrangementRevision(arrangement.revision.arrangement_id, "2"),
        AudioRevision(AudioRevisionRef("take", "original"), "f" * 64),
    )
    observation = ListenerObservation(
        take.original_audio.ref, "listener", EvidenceSource.FULL_MIX, ()
    )
    with pytest.raises(ValueError, match="arrangement revision"):
        TakeReview.create(take, arrangement, observation)


def test_review_uses_value_equality_for_evidence_and_revision_references(
    arrangement: Arrangement,
) -> None:
    audio = AudioRevisionRef("take", "original")
    take = Take(replace(arrangement.revision), AudioRevision(audio, "f" * 64))
    observation = ListenerObservation(
        replace(audio),
        "listener",
        EvidenceSource.ISOLATED_VOCAL,
        (
            ObservedWord(b"we".decode(), WordTiming(0, 20)),
            ObservedWord("softly", WordTiming(35, 41)),
        ),
    )
    review = TakeReview.create(take, arrangement, observation)
    assert review.outcome is ReviewOutcome.OMISSION
    assert review.observation.source is EvidenceSource.ISOLATED_VOCAL


def test_review_finds_the_neighbors_of_a_word_late_in_a_long_take() -> None:
    prelude = ("sing",) * 260
    arrangement = arrangement_with((*prelude, "with", "great", "joy"))
    heard = (
        *(ObservedWord(word) for word in prelude),
        ObservedWord("with", WordTiming(500, 520)),
        ObservedWord("joy", WordTiming(630, 680)),
    )
    review = assess_words(arrangement, heard)
    assert review.findings == (
        Finding(
            (ExpectedWord("great", 561, 0),),
            AuditionWindow(TimeSpan(500, 680), TimingPrecision.INFERRED),
        ),
    )


def test_review_preserves_an_extra_phrase_late_in_a_long_take() -> None:
    prelude = ("sing",) * 260
    arrangement = arrangement_with((*prelude, "with", "joy"))
    heard = tuple(
        ObservedWord(word) for word in (*prelude, "with", "all", "our", "joy")
    )

    review = assess_words(arrangement, heard)

    assert review.findings == (Finding((), None, (261, 262)),)


def test_the_review_keeps_immutable_evidence(
    arrangement: Arrangement,
) -> None:
    take = Take.create(arrangement.revision, "f" * 64)
    words = (
        ObservedWord("we", WordTiming(0, 10)),
        ObservedWord("softly", WordTiming(20, 30)),
    )
    observation = ListenerObservation(
        take.original_audio.ref, "listener", EvidenceSource.FULL_MIX, words
    )
    review = TakeReview.create(take, arrangement, observation)
    (finding,) = review.findings
    values = (
        (observation, "listener", "other listener"),
        (words[0], "text", "you"),
        (words[0].timing, "start_ms", 5),
        (review, "review_id", "other review"),
        (finding, "audition_window", None),
        (finding.audition_window, "precision", TimingPrecision.PRECISE),
    )
    for value, field, alternative in values:
        with pytest.raises(FrozenInstanceError):
            setattr(value, field, alternative)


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


@pytest.mark.parametrize(
    ("lead_end", "voices"), [(1300, ("backing",)), (1350, ("backing",)), (1410, ())]
)
def test_unplanned_lyrics_name_the_backing_context_when_timing_distinguishes_it(
    overlapping_echo_arrangement: Arrangement,
    lead_end: int,
    voices: tuple[str, ...],
) -> None:
    words = (
        ObservedWord("hold", WordTiming(300, 550)),
        ObservedWord("fast", WordTiming(580, 900)),
        ObservedWord("to", WordTiming(980, 1150)),
        ObservedWord("hope", WordTiming(1180, lead_end)),
        ObservedWord("hold", WordTiming(1200, 1350)),
        ObservedWord("now", WordTiming(int("1350"), 1450)),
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
    words = tuple(
        ObservedWord(word, WordTiming(index * 100, (index + 1) * 100))
        for index, word in enumerate(heard.split())
    )
    review = assess_words(overlapping_echo_arrangement, words)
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


def test_review_keeps_order_inside_two_separate_overlap_pairs() -> None:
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

    words = tuple(
        ObservedWord(word)
        for word in "start we hope sing in rest with for joy all end".split()
    )
    assert assess_words(arrangement, words).outcome is ReviewOutcome.MATCH
    # Swapping the backing words reverses the order within that placement.
    wrong_order = (*words[:7], words[9], words[8], words[7], words[10])
    assert assess_words(arrangement, wrong_order).outcome is not ReviewOutcome.MATCH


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
                overlaps_with=int("257"),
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


def _timed_lyrics(transcript: str) -> tuple[ObservedWord, ...]:
    return tuple(
        ObservedWord(word, WordTiming(index * 100, (index + 1) * 100))
        for index, word in enumerate(transcript.split())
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
