from .commands import SaveTakeReviewCommand
from .mapping.take_review_view import to_take_review_view
from .ports.outbound import TakeReviewLookup, TakeReviewStore
from .review_take import _assess_take, _require_matching_revision
from .views import TakeReviewView


class TakeReviewConflict(ValueError):
    """A save conflicts with the displayed arrangement or recorded evidence."""


class SaveTakeReview:
    def __init__(self, lookup: TakeReviewLookup, store: TakeReviewStore) -> None:
        self._lookup = lookup
        self._store = store

    def __call__(self, command: SaveTakeReviewCommand) -> TakeReviewView:
        _require_matching_revision(command.audio_revision, command.observation)
        saved = self._store.find(command.review_id)
        if saved is None:
            assessment = _assess_take(
                self._lookup,
                command.review_id,
                command.audio_revision,
                command.observation,
            )
            if assessment.arrangement_revision != command.arrangement_revision:
                raise TakeReviewConflict(
                    "The take's arrangement revision changed. Assess the replay again."
                )
            saved = self._store.save_if_absent(assessment)
        if saved.arrangement_revision != command.arrangement_revision:
            raise TakeReviewConflict(
                f"Review {command.review_id!r} already records a different "
                "arrangement revision. Use a new review ID."
            )
        if saved.observation != command.observation:
            raise TakeReviewConflict(
                f"Review {command.review_id!r} already records different evidence."
            )
        return to_take_review_view(saved)
