from bible_music.domain.finalist_list import FinalistList
from bible_music.domain.rubric_review import RubricReview

from .commands import ChooseKeeperCommand, ExportKeeperCommand, ExportWavCommand
from .errors import TakeReviewInputNotFound
from .mapping.finalist_views import to_finalist_list_view, to_saved_keeper_view
from .mapping.rubric_review_view import to_producer_rubric_view
from .ports.inbound import ExportWavPort
from .ports.outbound import (
    KeeperSelectionWriter,
    ReviewedRubricCatalog,
    RubricComparisonReader,
    RubricReviewLookup,
    SavedKeeperLookup,
    SavedKeeperSelectionLookup,
)
from .queries import GetFinalistsQuery, GetKeeperSelectionQuery
from .views import ExportWavView, FinalistListView, KeeperSelectionView, SavedKeeperView


class GetFinalists:
    def __init__(self, reviews: RubricComparisonReader) -> None:
        self._reviews = reviews

    def __call__(self, query: GetFinalistsQuery) -> FinalistListView:
        passage = query.song_passage
        rubric = self._reviews.find_rubric(
            passage, query.rubric_name, query.rubric_revision
        )
        if rubric is None:
            raise TakeReviewInputNotFound(
                f"Rubric {query.rubric_name!r} revision {query.rubric_revision!r} "
                "has no reviews for this song passage."
            )
        reviews = self._reviews.current_reviews(passage, rubric)
        return to_finalist_list_view(
            FinalistList.create(passage, rubric, reviews, query.count)
        )


class GetKeeperSelection:
    def __init__(
        self,
        rubrics: ReviewedRubricCatalog,
        selections: SavedKeeperSelectionLookup,
    ) -> None:
        self._rubrics = rubrics
        self._selections = selections

    def __call__(self, query: GetKeeperSelectionQuery) -> KeeperSelectionView:
        passage = query.song_passage
        rubrics = self._rubrics.list_rubrics(passage)
        saved = self._selections.find_keeper_selection(passage)
        return KeeperSelectionView(
            tuple(to_producer_rubric_view(rubric) for rubric in rubrics),
            to_saved_keeper_view(saved) if saved is not None else None,
        )


class ChooseKeeper:
    def __init__(
        self,
        reviews: RubricReviewLookup,
        selections: KeeperSelectionWriter,
    ) -> None:
        self._reviews = reviews
        self._selections = selections

    def __call__(self, command: ChooseKeeperCommand) -> SavedKeeperView:
        if not command.review_ids:
            raise ValueError("Choose a keeper from a list of finalists.")
        reviews = tuple(
            self._require_review(review_id) for review_id in command.review_ids
        )
        first_review, *_ = reviews
        finalists = FinalistList.create(
            command.song_passage, first_review.rubric, reviews, len(reviews)
        )
        ranked_ids = tuple(entry.review_id for entry in finalists.finalists)
        if ranked_ids == command.review_ids:
            selected = finalists.choose_keeper(command.audio_revision)
            self._selections.save_keeper_selection(selected)
            return to_saved_keeper_view(selected)
        raise ValueError(
            "The saved choice must use the list of finalists in its displayed order."
        )

    def _require_review(self, review_id: str) -> RubricReview:
        review = self._reviews.find_review(review_id)
        if review is None:
            raise TakeReviewInputNotFound(f"Rubric review {review_id!r} was not found.")
        return review


class ExportKeeper:
    def __init__(self, keepers: SavedKeeperLookup, export: ExportWavPort) -> None:
        self._keepers = keepers
        self._export = export

    def __call__(self, command: ExportKeeperCommand) -> ExportWavView:
        keeper = self._keepers.find_keeper(command.song_passage)
        if keeper is None:
            raise TakeReviewInputNotFound(
                "Choose a keeper for this song passage before exporting."
            )
        if keeper != command.expected_keeper:
            raise TakeReviewInputNotFound(
                "The saved keeper changed. Reopen keeper selection before exporting."
            )
        return self._export(ExportWavCommand(keeper, command.destination))
