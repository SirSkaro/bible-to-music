from dataclasses import FrozenInstanceError, replace
from datetime import UTC, datetime, timedelta, timezone
from typing import cast
from uuid import UUID

import pytest

from bible_music.domain.arrangement import (
    Arrangement,
    ArrangementRevision,
    ExpectedWord,
    LyricPlacement,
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
from tests.fixtures.take_reviews import assess_words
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
