from dataclasses import replace
from unittest.mock import create_autospec

import pytest

from bible_music.app.take_review.commands import SaveTakeReviewCommand
from bible_music.app.take_review.get_saved_take_review import (
    GetSavedTakeReview,
    SavedTakeReviewNotFound,
)
from bible_music.app.take_review.ports.outbound import TakeReviewLookup, TakeReviewStore
from bible_music.app.take_review.queries import AssessTakeQuery, GetSavedTakeReviewQuery
from bible_music.app.take_review.review_take import ReviewTake
from bible_music.app.take_review.save_take_review import (
    SaveTakeReview,
    TakeReviewConflict,
)
from bible_music.app.take_review.views import (
    AuditionWindowView,
    FindingView,
    TimingPrecisionView,
)
from bible_music.domain.take_review import TakeReview

pytestmark = [pytest.mark.component, pytest.mark.q2]


class InMemoryReviewStore:
    def __init__(self) -> None:
        self._reviews: dict[str, TakeReview] = {}

    def find(self, review_id: str) -> TakeReview | None:
        return self._reviews.get(review_id)

    def save_if_absent(self, review: TakeReview) -> TakeReview:
        return self._reviews.setdefault(review.review_id, review)


def command_for(query: AssessTakeQuery) -> SaveTakeReviewCommand:
    return SaveTakeReviewCommand(
        query.review_id, query.audio_revision, query.observation
    )


def test_a_producer_can_save_and_read_back_the_assessment(
    replayed_take: tuple[TakeReviewLookup, AssessTakeQuery],
) -> None:
    lookup, assessment = replayed_take
    store = InMemoryReviewStore()

    saved = SaveTakeReview(lookup, store)(command_for(assessment))
    read_back = GetSavedTakeReview(store)(GetSavedTakeReviewQuery(saved.review_id))

    assert read_back == saved == ReviewTake(lookup)(assessment)
    assert read_back.findings == (
        FindingView(
            "with", 12, 0, AuditionWindowView(220, 1100, TimingPrecisionView.INFERRED)
        ),
    )


def test_retry_uses_the_stored_review_and_different_evidence_conflicts(
    replayed_take: tuple[TakeReviewLookup, AssessTakeQuery],
) -> None:
    lookup, assessment = replayed_take
    command = command_for(assessment)
    store = InMemoryReviewStore()
    saved = SaveTakeReview(lookup, store)(command)
    unavailable = create_autospec(TakeReviewLookup, instance=True, spec_set=True)
    unavailable.load.side_effect = KeyError
    retry = SaveTakeReview(unavailable, store)

    assert retry(replace(command, observation=replace(command.observation))) == saved

    different = replace(command.observation, listener="another listener")
    with pytest.raises(TakeReviewConflict, match="already records different evidence"):
        retry(replace(command, observation=different))

    assert (
        GetSavedTakeReview(store)(GetSavedTakeReviewQuery(command.review_id)) == saved
    )


def test_a_competing_write_reports_a_conflict_through_the_application(
    replayed_take: tuple[TakeReviewLookup, AssessTakeQuery],
) -> None:
    lookup, assessment = replayed_take
    command = command_for(assessment)
    store = InMemoryReviewStore()
    different = replace(command.observation, listener="the other listener")
    SaveTakeReview(lookup, store)(replace(command, observation=different))
    contention = create_autospec(TakeReviewStore, instance=True, spec_set=True)
    contention.find.return_value = None
    contention.save_if_absent.side_effect = store.save_if_absent
    save = SaveTakeReview(lookup, contention)

    with pytest.raises(TakeReviewConflict, match="already records different evidence"):
        save(command)


def test_assessment_and_mismatched_evidence_leave_review_history_empty(
    replayed_take: tuple[TakeReviewLookup, AssessTakeQuery],
) -> None:
    lookup, assessment = replayed_take
    store = InMemoryReviewStore()
    command = command_for(assessment)
    save = SaveTakeReview(lookup, store)
    wrong_revision = replace(assessment.audio_revision, revision="another revision")
    ReviewTake(lookup)(assessment)

    with pytest.raises(ValueError, match="different audio revision"):
        save(replace(command, audio_revision=wrong_revision))

    with pytest.raises(SavedTakeReviewNotFound, match=assessment.review_id):
        GetSavedTakeReview(store)(GetSavedTakeReviewQuery(assessment.review_id))
