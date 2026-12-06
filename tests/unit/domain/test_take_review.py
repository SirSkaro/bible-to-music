from dataclasses import FrozenInstanceError, replace

import pytest

from bible_music.domain.arrangement import (
    Arrangement,
    ArrangementRevision,
    ExpectedWord,
    LyricPlacement,
)
from bible_music.domain.scripture import (
    PassagePlanRevision,
    ScriptureRange,
    SongPassage,
)
from bible_music.domain.take import AudioRevisionRef, Take
from bible_music.domain.take_review import (
    AuditionWindow,
    EvidenceSource,
    Finding,
    ListenerObservation,
    ObservedWord,
    ReviewOutcome,
    ReviewReuseConflict,
    TakeReview,
    TimeSpan,
    TimingPrecision,
)

pytestmark = [pytest.mark.unit, pytest.mark.q2]


@pytest.fixture
def repeated_chorus_arrangement() -> Arrangement:
    source = ScriptureRange("edition", 10, 16)
    chorus = ScriptureRange("edition", 14, 16)
    return Arrangement(
        ArrangementRevision("arrangement", "1"),
        SongPassage(PassagePlanRevision("plan", "1"), source),
        ("we", "sing", "with", "joy", "give", "thanks"),
        (
            LyricPlacement("verse", "lead", ScriptureRange("edition", 10, 14)),
            LyricPlacement("chorus", "lead", chorus),
            LyricPlacement("chorus", "lead", chorus, repeat=True),
        ),
    )


def test_take_review_locates_a_missing_lead_word_and_accepts_the_repeated_chorus(
    repeated_chorus_arrangement: Arrangement,
) -> None:
    arrangement = repeated_chorus_arrangement
    take = Take(arrangement.revision, AudioRevisionRef("take", "original"))
    observation = ListenerObservation(
        take.original_audio,
        "synthetic listener",
        EvidenceSource.FULL_MIX,
        (
            ObservedWord("we", TimeSpan(0, 200)),
            ObservedWord("sing", TimeSpan(220, 560)),
            ObservedWord("joy", TimeSpan(790, 1100)),
            ObservedWord("give"),
            ObservedWord("thanks"),
            ObservedWord("give"),
            ObservedWord("thanks"),
        ),
    )

    review = TakeReview.assess("review", take, arrangement, observation)

    assert review.audio_revision == take.original_audio
    assert review.arrangement_revision == arrangement.revision
    assert review.observation == observation
    assert review.outcome is ReviewOutcome.OMISSION
    assert review.findings == (
        Finding(
            ExpectedWord("with", 12, 0),
            AuditionWindow(TimeSpan(220, 1100), TimingPrecision.INFERRED),
        ),
    )


def test_review_compares_lyric_spelling_and_preserves_the_omission_evidence() -> None:
    verse = ScriptureRange("edition", 10, 14)
    arrangement = Arrangement(
        ArrangementRevision("arrangement", "1"),
        SongPassage(PassagePlanRevision("plan", "1"), verse),
        ("the", "Lord’s", "Great", "glory"),
        (LyricPlacement("Verse", "lead", verse),),
    )
    words = (
        ObservedWord("ＴＨＥ", TimeSpan(0, 200)),
        ObservedWord("lord's", TimeSpan(220, 560)),
        ObservedWord("GLORY", TimeSpan(790, 1100)),
    )

    review = assess_words(arrangement, words)

    assert review.outcome is ReviewOutcome.OMISSION
    assert review.observation.words == words
    assert review.findings == (
        Finding(
            ExpectedWord("Great", 12, 0),
            AuditionWindow(TimeSpan(220, 1100), TimingPrecision.INFERRED),
        ),
    )


def arrangement_with(words: tuple[str, ...]) -> Arrangement:
    source = ScriptureRange("edition", 300, 300 + len(words))
    return Arrangement(
        ArrangementRevision("arrangement", "1"),
        SongPassage(PassagePlanRevision("plan", "1"), source),
        words,
        (LyricPlacement("verse", "lead", source),),
    )


@pytest.fixture
def arrangement() -> Arrangement:
    return arrangement_with(("we", "sing", "softly"))


def assess_words(
    arrangement: Arrangement, words: tuple[ObservedWord, ...]
) -> TakeReview:
    take = Take(arrangement.revision, AudioRevisionRef("take", "original"))
    observation = ListenerObservation(
        take.original_audio, "listener", EvidenceSource.FULL_MIX, words
    )
    return TakeReview.assess("review", take, arrangement, observation)


def test_review_accepts_both_placements_of_a_repeated_chorus(
    repeated_chorus_arrangement: Arrangement,
) -> None:
    heard = ("we", "sing", "with", "joy", "give", "thanks", "give", "thanks")
    review = assess_words(
        repeated_chorus_arrangement, tuple(ObservedWord(word) for word in heard)
    )
    assert (review.review_id, review.outcome, review.findings) == (
        "review",
        ReviewOutcome.MATCH,
        (),
    )


@pytest.mark.parametrize(
    ("heard", "expected"),
    [
        (("we", "sing"), ("we", "sing", b"sing".decode())),
        (("sing", "joyful"), ("we", "sing", "softly")),
        (("sing", "warmly"), ("we", "sing", "softly")),
        (("sing",), ("we", "sing", "softly")),
        (("we", "sing", "softly", "again"), ("we", "sing", "softly")),
        (("we", "sing", "quietly"), ("we", "sing", "softly")),
    ],
)
def test_review_leaves_an_ambiguous_or_more_complex_difference_inconclusive(
    heard: tuple[str, ...], expected: tuple[str, ...]
) -> None:
    arrangement = arrangement_with(expected)
    review = assess_words(arrangement, tuple(ObservedWord(word) for word in heard))
    assert (review.outcome, review.findings) == (ReviewOutcome.INCONCLUSIVE, ())


def test_review_cannot_locate_an_omission_between_identical_words_late_in_a_take() -> (
    None
):
    source = ScriptureRange("edition", 10, 16)
    arrangement = Arrangement(
        ArrangementRevision("arrangement", "1"),
        SongPassage(PassagePlanRevision("plan", "1"), source),
        ("we", "sing", "with", "joy", "joy", "today"),
        (LyricPlacement("verse", "lead", source),),
    )
    heard = tuple(ObservedWord(word) for word in ("we", "sing", "with", "joy", "today"))

    review = assess_words(arrangement, heard)

    assert (review.outcome, review.findings) == (ReviewOutcome.INCONCLUSIVE, ())


@pytest.mark.parametrize(
    ("observed", "omission"),
    [
        ((("sing", (0, 10)), ("softly", (15, 20))), "we"),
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
        ObservedWord(word, TimeSpan(*timing) if timing else None)
        for word, timing in observed
    )
    review = assess_words(arrangement, heard)
    assert review.outcome is ReviewOutcome.OMISSION
    assert review.findings[0].omitted_word.text == omission
    assert review.findings[0].audition_window is None


def test_review_can_infer_a_phrase_window_when_the_observed_intervals_touch(
    arrangement: Arrangement,
) -> None:
    review = assess_words(
        arrangement,
        (ObservedWord("we", TimeSpan(0, 10)), ObservedWord("softly", TimeSpan(10, 20))),
    )
    assert review.findings[0].audition_window == AuditionWindow(
        TimeSpan(0, 20), TimingPrecision.INFERRED
    )


@pytest.mark.parametrize("bounds", [(-1, 1), (1, 1), (2, 1)])
def test_word_timing_requires_a_positive_interval_from_a_nonnegative_start(
    bounds: tuple[int, int],
) -> None:
    with pytest.raises(ValueError, match="ordered nonnegative bounds"):
        TimeSpan(*bounds)


def test_review_rejects_an_observation_for_a_different_audio_revision(
    arrangement: Arrangement,
) -> None:
    take = Take(arrangement.revision, AudioRevisionRef("take", "original"))
    observation = ListenerObservation(
        AudioRevisionRef("take", "repair"),
        "listener",
        EvidenceSource.ISOLATED_VOCAL,
        (),
    )
    with pytest.raises(ValueError, match="different audio revision"):
        TakeReview.assess("review", take, arrangement, observation)


def test_review_rejects_a_different_arrangement_revision(
    arrangement: Arrangement,
) -> None:
    take = Take(
        ArrangementRevision(arrangement.revision.arrangement_id, "2"),
        AudioRevisionRef("take", "original"),
    )
    observation = ListenerObservation(
        take.original_audio, "listener", EvidenceSource.FULL_MIX, ()
    )
    with pytest.raises(ValueError, match="arrangement revision"):
        TakeReview.assess("review", take, arrangement, observation)


def test_review_uses_value_equality_for_evidence_and_revision_references(
    arrangement: Arrangement,
) -> None:
    audio = AudioRevisionRef("take", "original")
    take = Take(replace(arrangement.revision), audio)
    observation = ListenerObservation(
        replace(audio),
        "listener",
        EvidenceSource.ISOLATED_VOCAL,
        (
            ObservedWord(b"we".decode(), TimeSpan(0, 20)),
            ObservedWord("softly", TimeSpan(35, 41)),
        ),
    )
    review = TakeReview.assess("review", take, arrangement, observation)
    assert review.outcome is ReviewOutcome.OMISSION
    assert review.observation.source is EvidenceSource.ISOLATED_VOCAL


def test_review_finds_the_neighbors_of_a_word_late_in_a_long_take() -> None:
    prelude = ("sing",) * 260
    arrangement = arrangement_with((*prelude, "with", "great", "joy"))
    heard = (
        *(ObservedWord(word) for word in prelude),
        ObservedWord("with", TimeSpan(500, 520)),
        ObservedWord("joy", TimeSpan(630, 680)),
    )
    review = assess_words(arrangement, heard)
    assert review.findings == (
        Finding(
            ExpectedWord("great", 561, 0),
            AuditionWindow(TimeSpan(500, 680), TimingPrecision.INFERRED),
        ),
    )


def test_the_review_keeps_immutable_evidence(
    arrangement: Arrangement,
) -> None:
    take = Take(arrangement.revision, AudioRevisionRef("take", "original"))
    words = (
        ObservedWord("we", TimeSpan(0, 10)),
        ObservedWord("softly", TimeSpan(20, 30)),
    )
    observation = ListenerObservation(
        take.original_audio, "listener", EvidenceSource.FULL_MIX, words
    )
    review = TakeReview.assess("review", take, arrangement, observation)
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


def test_review_identity_can_be_reused_with_the_same_inputs(
    arrangement: Arrangement,
) -> None:
    review = assess_words(arrangement, (ObservedWord("we"), ObservedWord("softly")))

    assert (
        review.reuse_conflict(
            replace(review.arrangement_revision),
            replace(review.observation),
            replace(arrangement).content_digest(),
        )
        is None
    )


@pytest.mark.parametrize(
    ("revision", "heard_word", "conflict"),
    [
        ("2", "we", ReviewReuseConflict.ARRANGEMENT_REVISION),
        ("1", "We", ReviewReuseConflict.OBSERVATION),
        ("2", "We", ReviewReuseConflict.ARRANGEMENT_REVISION),
    ],
)
def test_review_reuse_identifies_changes_to_its_recorded_inputs(
    arrangement: Arrangement,
    revision: str,
    heard_word: str,
    conflict: ReviewReuseConflict,
) -> None:
    review = assess_words(arrangement, (ObservedWord("we"), ObservedWord("softly")))
    requested_revision = replace(review.arrangement_revision, revision=revision)
    requested_observation = replace(
        review.observation, words=(ObservedWord(heard_word), ObservedWord("softly"))
    )

    assert (
        review.reuse_conflict(
            requested_revision, requested_observation, arrangement.content_digest()
        )
        is conflict
    )


def test_review_identity_binds_to_voice_placement_even_if_lyrics_match(
    arrangement: Arrangement,
) -> None:
    review = assess_words(arrangement, (ObservedWord("we"), ObservedWord("softly")))
    revised = replace(
        arrangement,
        placements=(
            replace(arrangement.placements[0], voice="another voice"),
            *arrangement.placements[1:],
        ),
    )

    assert (
        review.reuse_conflict(
            revised.revision, review.observation, revised.content_digest()
        )
        is ReviewReuseConflict.ARRANGEMENT_CONTENT
    )
    revised_review = assess_words(revised, review.observation.words)
    assert (
        revised_review.reuse_conflict(
            arrangement.revision, review.observation, arrangement.content_digest()
        )
        is ReviewReuseConflict.ARRANGEMENT_CONTENT
    )


def test_review_reuse_requires_a_verified_arrangement(
    arrangement: Arrangement,
) -> None:
    review = assess_words(arrangement, (ObservedWord("we"), ObservedWord("softly")))
    legacy = replace(review, arrangement_digest=None)

    assert (
        legacy.reuse_conflict(
            arrangement.revision, review.observation, arrangement.content_digest()
        )
        is ReviewReuseConflict.UNVERIFIED_ARRANGEMENT
    )
