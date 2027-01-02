from bible_music.app.views import TakeAudioReferenceView
from bible_music.domain.blind_screening import BlindScreening, ScreenedFinding
from bible_music.domain.take import AudioRevisionRef
from bible_music.domain.take_review import (
    EvidenceSource,
    ObservedWord,
    ReviewOutcome,
    TakeReview,
    TimingPrecision,
)

from ..views import (
    AuditionWindowView,
    CriterionAssessmentView,
    EvidenceSourceView,
    ExpectedWordView,
    FindingView,
    ObservedWordView,
    PendingReviewsView,
    ReviewOutcomeView,
    SavedTakeReviewSummaryView,
    ScreeningView,
    TakeReviewView,
    TimingPrecisionView,
)

_OUTCOMES = {
    ReviewOutcome.MATCH: ReviewOutcomeView.MATCH,
    ReviewOutcome.OMISSION: ReviewOutcomeView.OMISSION,
    ReviewOutcome.INCONCLUSIVE: ReviewOutcomeView.INCONCLUSIVE,
    ReviewOutcome.LYRIC_DIFFERENCES: ReviewOutcomeView.LYRIC_DIFFERENCES,
}
_EVIDENCE_SOURCES = {
    EvidenceSource.FULL_MIX: EvidenceSourceView.FULL_MIX,
    EvidenceSource.ISOLATED_VOCAL: EvidenceSourceView.ISOLATED_VOCAL,
}
_PRECISIONS = {
    TimingPrecision.PRECISE: TimingPrecisionView.PRECISE,
    TimingPrecision.APPROXIMATE: TimingPrecisionView.APPROXIMATE,
    TimingPrecision.INFERRED: TimingPrecisionView.INFERRED,
}


def to_saved_take_review_summary_view(
    review_id: str,
    listener: str,
    evidence_source: EvidenceSource,
    outcome: ReviewOutcome,
    created_at: str,
) -> SavedTakeReviewSummaryView:
    return SavedTakeReviewSummaryView(
        review_id,
        listener,
        _EVIDENCE_SOURCES[evidence_source],
        _OUTCOMES[outcome],
        created_at,
    )


def to_pending_reviews_view(
    originals: tuple[AudioRevisionRef, ...],
) -> PendingReviewsView:
    return PendingReviewsView(
        tuple(TakeAudioReferenceView(ref.take_id, ref.revision) for ref in originals)
    )


def to_review_summary_view(review: TakeReview) -> SavedTakeReviewSummaryView:
    return to_saved_take_review_summary_view(
        review.review_id,
        review.observation.listener,
        review.observation.source,
        review.outcome,
        review.created_at.isoformat(timespec="microseconds"),
    )


def to_take_review_view(screening: BlindScreening) -> TakeReviewView:
    """Keep the screening together with the exact review it explains."""
    review = screening.review
    observed_words = tuple(
        _observed_word_view(word) for word in review.observation.words
    )
    return TakeReviewView(
        review_id=review.review_id,
        take_id=review.audio_revision.take_id,
        audio_revision=review.audio_revision.revision,
        arrangement_id=review.arrangement_revision.arrangement_id,
        arrangement_revision=review.arrangement_revision.revision,
        listener=review.observation.listener,
        evidence_source=_EVIDENCE_SOURCES[review.observation.source],
        observed_words=observed_words,
        outcome=_OUTCOMES[review.outcome],
        findings=tuple(
            _finding_view(item, observed_words) for item in screening.findings
        ),
        screening=ScreeningView(
            screening.rubric_name,
            screening.rubric_revision,
            tuple(
                CriterionAssessmentView(
                    item.criterion, item.judgment.value, item.reason
                )
                for item in screening.assessments
            ),
        ),
    )


def _observed_word_view(word: ObservedWord) -> ObservedWordView:
    timing = word.timing
    if timing is None:
        return ObservedWordView(word.text, None, None, None)
    return ObservedWordView(
        word.text, timing.start_ms, timing.end_ms, _PRECISIONS[timing.precision]
    )


def _finding_view(
    item: ScreenedFinding, observed_words: tuple[ObservedWordView, ...]
) -> FindingView:
    finding = item.finding
    window = finding.audition_window
    return FindingView(
        tuple(
            ExpectedWordView(word.text, word.source_word_index, word.placement_index)
            for word in finding.expected_words
        ),
        AuditionWindowView(
            window.timing.start_ms,
            window.timing.end_ms,
            _PRECISIONS[window.precision],
        )
        if window
        else None,
        item.investigation,
        tuple(observed_words[index] for index in finding.observed_word_indexes),
        finding.unresolved,
        finding.voices,
    )
