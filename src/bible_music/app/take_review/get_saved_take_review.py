from bible_music.domain.blind_screening import BlindScreening

from .mapping.take_review_view import to_take_review_view
from .ports.outbound import SavedTakeReviewLookup
from .queries import GetSavedTakeReviewQuery
from .views import TakeReviewView


class SavedTakeReviewNotFound(LookupError):
    """The requested review identity has not been saved."""


class GetSavedTakeReview:
    def __init__(self, lookup: SavedTakeReviewLookup) -> None:
        self._lookup = lookup

    def __call__(self, query: GetSavedTakeReviewQuery) -> TakeReviewView:
        review = self._lookup.find(query.review_id)
        if review is None:
            raise SavedTakeReviewNotFound(
                f"Take review {query.review_id!r} is unavailable."
            )
        return to_take_review_view(BlindScreening(review))
