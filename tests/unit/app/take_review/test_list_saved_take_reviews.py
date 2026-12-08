from unittest.mock import create_autospec

import pytest

from bible_music.app.take_review.list_saved_take_reviews import ListSavedTakeReviews
from bible_music.app.take_review.ports.outbound import SavedTakeReviewHistory
from bible_music.app.take_review.queries import ListSavedTakeReviewsQuery
from bible_music.app.take_review.views import (
    EvidenceSourceView,
    ReviewOutcomeView,
    SavedTakeReviewSummaryView,
    SavedTakeReviewsView,
)
from bible_music.domain.take import AudioRevisionRef
from bible_music.domain.take_review import EvidenceSource, ReviewOutcome

pytestmark = [pytest.mark.unit, pytest.mark.q2]


def test_history_returns_the_summaries_for_the_requested_revision() -> None:
    revision = AudioRevisionRef("take", "original")
    history = create_autospec(SavedTakeReviewHistory, instance=True)
    history.list_for_revision.return_value = (
        ("review-a", "recorded model", EvidenceSource.FULL_MIX, ReviewOutcome.OMISSION),
        ("review-b", "producer", EvidenceSource.ISOLATED_VOCAL, ReviewOutcome.MATCH),
    )

    result = ListSavedTakeReviews(history)(ListSavedTakeReviewsQuery(revision))

    history.list_for_revision.assert_called_once_with(revision)
    assert result == SavedTakeReviewsView(
        (
            SavedTakeReviewSummaryView(
                "review-a",
                "recorded model",
                EvidenceSourceView.FULL_MIX,
                ReviewOutcomeView.OMISSION,
            ),
            SavedTakeReviewSummaryView(
                "review-b",
                "producer",
                EvidenceSourceView.ISOLATED_VOCAL,
                ReviewOutcomeView.MATCH,
            ),
        )
    )


def test_an_unreviewed_audio_revision_has_empty_history() -> None:
    revision = AudioRevisionRef("take", "original")
    history = create_autospec(SavedTakeReviewHistory, instance=True)
    history.list_for_revision.return_value = ()

    result = ListSavedTakeReviews(history)(ListSavedTakeReviewsQuery(revision))

    assert result == SavedTakeReviewsView(())
