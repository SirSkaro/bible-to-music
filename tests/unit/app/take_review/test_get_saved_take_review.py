from unittest.mock import create_autospec

import pytest

from bible_music.app.take_review.get_saved_take_review import (
    GetSavedTakeReview,
    SavedTakeReviewNotFound,
)
from bible_music.app.take_review.ports.outbound import (
    SavedTakeReviewLookup,
    TakeReviewLookup,
)
from bible_music.app.take_review.queries import AssessTakeQuery, GetSavedTakeReviewQuery
from bible_music.app.take_review.views import (
    AuditionWindowView,
    FindingView,
    TimingPrecisionView,
)
from bible_music.domain.take_review import TakeReview

pytestmark = [pytest.mark.unit, pytest.mark.q2]


def test_a_producer_can_retrieve_a_saved_omission_and_its_audition_window(
    replayed_take: tuple[TakeReviewLookup, AssessTakeQuery],
) -> None:
    take_lookup, assessment = replayed_take
    take, arrangement = take_lookup.load(assessment.audio_revision)
    recorded = TakeReview.assess(
        assessment.review_id, take, arrangement, assessment.observation
    )
    lookup = create_autospec(SavedTakeReviewLookup, instance=True, spec_set=True)
    lookup.find.return_value = recorded

    result = GetSavedTakeReview(lookup)(GetSavedTakeReviewQuery(recorded.review_id))

    lookup.find.assert_called_once_with(recorded.review_id)
    assert result.review_id == recorded.review_id
    assert result.audio_revision == assessment.audio_revision.revision
    assert result.findings == (
        FindingView(
            "with", 12, 0, AuditionWindowView(220, 1100, TimingPrecisionView.INFERRED)
        ),
    )


def test_an_unknown_saved_review_is_reported_by_id() -> None:
    lookup = create_autospec(SavedTakeReviewLookup, instance=True, spec_set=True)
    lookup.find.return_value = None

    with pytest.raises(SavedTakeReviewNotFound, match="missing-review"):
        GetSavedTakeReview(lookup)(GetSavedTakeReviewQuery("missing-review"))
