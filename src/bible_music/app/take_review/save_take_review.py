from bible_music.domain.take_review import ReviewReuseConflict, TakeReview

from .commands import SaveTakeReviewCommand
from .mapping.take_review_view import to_take_review_view
from .ports.outbound import TakeReviewLookup, TakeReviewStore
from .review_inputs import (
    _load_take_and_arrangement,
    _require_matching_observation_revision,
)
from .views import TakeReviewView

_REUSE_CONFLICT_DETAILS = {
    ReviewReuseConflict.ARRANGEMENT_REVISION: (
        "a different arrangement revision. Use a new review ID."
    ),
    ReviewReuseConflict.OBSERVATION: "different evidence.",
    ReviewReuseConflict.ARRANGEMENT_CONTENT: (
        "different arrangement content. Use a new arrangement revision and review ID."
    ),
    ReviewReuseConflict.UNVERIFIED_ARRANGEMENT: (
        "an assessment whose arrangement content could not be verified. Use a new review ID."
    ),
}


class TakeReviewConflict(ValueError):
    """A save conflicts with the displayed arrangement or recorded evidence."""


class SaveTakeReview:
    def __init__(self, lookup: TakeReviewLookup, store: TakeReviewStore) -> None:
        self._lookup = lookup
        self._store = store

    def __call__(self, command: SaveTakeReviewCommand) -> TakeReviewView:
        _require_matching_observation_revision(
            command.audio_revision, command.observation
        )
        saved = self._store.find(command.review_id)
        if saved is None:
            take, arrangement = _load_take_and_arrangement(
                self._lookup, command.audio_revision
            )
            assessment = TakeReview.assess(
                command.review_id, take, arrangement, command.observation
            )
            if assessment.arrangement_revision != command.arrangement_revision:
                raise TakeReviewConflict(
                    "The take's arrangement revision changed. Assess the replay again."
                )
            if assessment.arrangement_digest != command.arrangement_digest:
                raise TakeReviewConflict(
                    "The take's arrangement content changed. Assess the replay again."
                )
            saved = self._store.save_if_absent(assessment)
        conflict = saved.reuse_conflict(
            command.arrangement_revision,
            command.observation,
            command.arrangement_digest,
        )
        if conflict:
            detail = _REUSE_CONFLICT_DETAILS[conflict]
            raise TakeReviewConflict(
                f"Review {command.review_id!r} already records {detail}"
            )
        return to_take_review_view(saved)
