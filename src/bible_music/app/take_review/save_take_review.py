from bible_music.domain.take_review import TakeReview

from .commands import SaveTakeReviewCommand
from .mapping.take_review_view import to_take_review_view
from .ports.outbound import TakeReviewLookup, TakeReviewStore
from .review_inputs import (
    _load_take_and_arrangement,
    _require_matching_observation_revision,
)
from .views import TakeReviewView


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
