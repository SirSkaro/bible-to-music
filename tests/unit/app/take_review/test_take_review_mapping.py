from datetime import UTC, datetime

import pytest

from bible_music.app.take_review.mapping.take_review_view import to_take_review_view
from bible_music.app.take_review.views import (
    AuditionWindowView,
    CriterionAssessmentView,
    EvidenceSourceView,
    ExpectedWordView,
    FindingView,
    ObservedWordView,
    ReviewOutcomeView,
    ScreeningView,
    TakeReviewView,
    TimingPrecisionView,
)
from bible_music.domain.arrangement import ArrangementRevision, ExpectedWord
from bible_music.domain.blind_screening import BlindScreening
from bible_music.domain.take import AudioRevisionRef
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
)

pytestmark = [pytest.mark.unit, pytest.mark.q1]
CREATED_AT = datetime(2026, 12, 10, 15, 30, tzinfo=UTC)


@pytest.mark.parametrize(
    ("window", "expected_window"),
    [
        (
            AuditionWindow(TimeSpan(0, 760), TimingPrecision.INFERRED),
            AuditionWindowView(0, 760, TimingPrecisionView.INFERRED),
        ),
        (None, None),
    ],
)
def test_review_projection_preserves_revision_and_observation_evidence(
    window: AuditionWindow | None, expected_window: AuditionWindowView | None
) -> None:
    review = TakeReview(
        "review-2",
        ArrangementRevision("arrangement-a", "arrangement-v3"),
        ListenerObservation(
            AudioRevisionRef("take-b", "audio-v2"),
            "replayed listener",
            EvidenceSource.ISOLATED_VOCAL,
            (
                ObservedWord("we", WordTiming(0, 110, TimingPrecision.APPROXIMATE)),
                ObservedWord("today"),
            ),
        ),
        ReviewOutcome.OMISSION,
        (
            Finding(
                (ExpectedWord("sing", 15, 2), ExpectedWord("again", 16, 3)), window
            ),
            Finding((ExpectedWord("softly", 18, 3),), None),
        ),
        created_at=CREATED_AT,
    )
    assert to_take_review_view(BlindScreening(review)) == TakeReviewView(
        review_id="review-2",
        take_id="take-b",
        audio_revision="audio-v2",
        arrangement_id="arrangement-a",
        arrangement_revision="arrangement-v3",
        listener="replayed listener",
        evidence_source=EvidenceSourceView.ISOLATED_VOCAL,
        observed_words=(
            ObservedWordView("we", 0, 110, TimingPrecisionView.APPROXIMATE),
            ObservedWordView("today", None, None, None),
        ),
        outcome=ReviewOutcomeView.OMISSION,
        findings=(
            FindingView(
                (ExpectedWordView("sing", 15, 2), ExpectedWordView("again", 16, 3)),
                expected_window,
                "Check whether the singer or the listener skipped the words.",
            ),
            FindingView(
                (ExpectedWordView("softly", 18, 3),),
                None,
                "Check whether the singer or the listener skipped the words.",
            ),
        ),
        screening=ScreeningView(
            "Built-in screening",
            "1",
            (
                CriterionAssessmentView(
                    "Transcript", "differs", "The listener left out arranged words."
                ),
                CriterionAssessmentView(
                    "Memorization",
                    "unassessed",
                    "A transcript cannot tell us what a learner will repeat.",
                ),
                CriterionAssessmentView(
                    "Pronunciation",
                    "unassessed",
                    "Spelling can hide a mispronounced syllable.",
                ),
                CriterionAssessmentView(
                    "Musical quality",
                    "unassessed",
                    "A transcript leaves out melody and delivery.",
                ),
            ),
        ),
    )


def test_review_projection_keeps_only_the_heard_words_for_each_finding() -> None:
    review = TakeReview(
        "review-2",
        ArrangementRevision("arrangement-a", "v3"),
        ListenerObservation(
            AudioRevisionRef("take-b", "v2"),
            "replayed listener",
            EvidenceSource.FULL_MIX,
            (
                ObservedWord("we"),
                ObservedWord("speak", WordTiming(20, 35, TimingPrecision.APPROXIMATE)),
                ObservedWord("today"),
                ObservedWord("amen"),
            ),
        ),
        ReviewOutcome.LYRIC_DIFFERENCES,
        (
            Finding(
                (ExpectedWord("sing", 15, 2),),
                AuditionWindow(TimeSpan(20, 35), TimingPrecision.APPROXIMATE),
                (1,),
            ),
            Finding((), None, (3,)),
        ),
        created_at=CREATED_AT,
    )

    result = to_take_review_view(BlindScreening(review))

    assert result.outcome.value == "lyric_differences"
    assert result.findings == (
        FindingView(
            (ExpectedWordView("sing", 15, 2),),
            AuditionWindowView(20, 35, TimingPrecisionView.APPROXIMATE),
            "Which wording would a learner repeat?",
            (ObservedWordView("speak", 20, 35, TimingPrecisionView.APPROXIMATE),),
        ),
        FindingView(
            (),
            None,
            "Do the extra words reinforce the text or compete with it?",
            (ObservedWordView("amen", None, None, None),),
        ),
    )


def test_review_projection_preserves_an_unresolved_region() -> None:
    review = TakeReview(
        "review-3",
        ArrangementRevision("arrangement-a", "v3"),
        ListenerObservation(
            AudioRevisionRef("take-b", "v2"),
            "replayed listener",
            EvidenceSource.FULL_MIX,
            (ObservedWord("joy"),),
        ),
        ReviewOutcome.INCONCLUSIVE,
        (
            Finding(
                (ExpectedWord("joy", 15, 2), ExpectedWord("joy", 16, 2)),
                None,
                (0,),
                unresolved=True,
                voices=("lead", "backing"),
            ),
        ),
        created_at=CREATED_AT,
    )

    assert to_take_review_view(BlindScreening(review)).findings == (
        FindingView(
            (ExpectedWordView("joy", 15, 2), ExpectedWordView("joy", 16, 2)),
            None,
            "Listen for each part. Which voice carries the words?",
            (ObservedWordView("joy", None, None, None),),
            unresolved=True,
            voices=("lead", "backing"),
        ),
    )
