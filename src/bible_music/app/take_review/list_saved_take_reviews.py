from .mapping.take_review_view import to_saved_take_review_summary_view
from .ports.outbound import SavedTakeReviewHistory
from .queries import ListSavedTakeReviewsQuery
from .views import SavedTakeReviewsView


class ListSavedTakeReviews:
    def __init__(self, history: SavedTakeReviewHistory) -> None:
        self._history = history

    def __call__(self, query: ListSavedTakeReviewsQuery) -> SavedTakeReviewsView:
        reviews = self._history.list_for_revision(query.audio_revision)
        return SavedTakeReviewsView(
            tuple(to_saved_take_review_summary_view(*review) for review in reviews)
        )
