from datetime import UTC, datetime

import pytest

from bible_music.app.take_review.mapping.take_review_view import to_take_review_view
from bible_music.app.take_review.views import (
    AuditionWindowView,
    EvidenceSourceView,
    ExpectedWordView,
    FindingView,
    ObservedWordView,
    ReviewOutcomeView,
    TakeReviewView,
    TimingPrecisionView,
)
from bible_music.domain.arrangement import ArrangementRevision, ExpectedWord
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
                ObservedWord("we", TimeSpan(0, 110), TimingPrecision.APPROXIMATE),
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
    assert to_take_review_view(review) == TakeReviewView(
        review_id="review-2",
        take_id="take-b",
        audio_revision="audio-v2",
        arrangement_id="arrangement-a",
        arrangement_revision="arrangement-v3",
        listener="replayed listener",
        evidence_source=EvidenceSourceView.ISOLATED_VOCAL,
        observed_words=(
            ObservedWordView("we", 0, 110, TimingPrecisionView.APPROXIMATE),
            ObservedWordView("today", None, None, TimingPrecisionView.PRECISE),
        ),
        outcome=ReviewOutcomeView.OMISSION,
        findings=(
            FindingView(
                (ExpectedWordView("sing", 15, 2), ExpectedWordView("again", 16, 3)),
                expected_window,
            ),
            FindingView((ExpectedWordView("softly", 18, 3),), None),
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
                ObservedWord("speak", TimeSpan(20, 35), TimingPrecision.APPROXIMATE),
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

    result = to_take_review_view(review)

    assert result.outcome.value == "lyric_differences"
    assert result.findings == (
        FindingView(
            (ExpectedWordView("sing", 15, 2),),
            AuditionWindowView(20, 35, TimingPrecisionView.APPROXIMATE),
            (ObservedWordView("speak", 20, 35, TimingPrecisionView.APPROXIMATE),),
        ),
        FindingView(
            (),
            None,
            (ObservedWordView("amen", None, None, TimingPrecisionView.PRECISE),),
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

    assert to_take_review_view(review).findings == (
        FindingView(
            (ExpectedWordView("joy", 15, 2), ExpectedWordView("joy", 16, 2)),
            None,
            (ObservedWordView("joy", None, None, TimingPrecisionView.PRECISE),),
            unresolved=True,
            voices=("lead", "backing"),
        ),
    )
