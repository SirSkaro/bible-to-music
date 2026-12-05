from bible_music.domain.take_review import TakeReview

from .errors import TakeReviewInputNotFound as TakeReviewInputNotFound
from .mapping.take_review_view import to_take_review_view
from .ports.outbound import TakeReviewLookup
from .queries import AssessTakeQuery
from .review_inputs import (
    _load_take_and_arrangement,
    _require_matching_observation_revision,
)
from .views import TakeReviewView


class ReviewTake:
    def __init__(self, lookup: TakeReviewLookup) -> None:
        self._lookup = lookup

    def __call__(self, query: AssessTakeQuery) -> TakeReviewView:
        """Assess an imported take using a recorded listener observation."""
        _require_matching_observation_revision(query.audio_revision, query.observation)
        take, arrangement = _load_take_and_arrangement(
            self._lookup, query.audio_revision
        )
        return to_take_review_view(
            TakeReview.assess(query.review_id, take, arrangement, query.observation)
        )
