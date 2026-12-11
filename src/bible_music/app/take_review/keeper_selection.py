from bible_music.domain.arrangement import Arrangement
from bible_music.domain.finalist_list import FinalistList
from bible_music.domain.rubric_review import ProducerRubric, RubricReview
from bible_music.domain.take import AudioRevisionRef, Take
from bible_music.domain.take_review import TakeReview

from .commands import (
    ChooseKeeperCommand,
    ExportKeeperCommand,
    ExportWavCommand,
    RecordRubricReviewCommand,
)
from .errors import TakeReviewInputNotFound
from .mapping.finalist_views import (
    to_finalist_list_view,
    to_producer_rubric_view,
    to_rubric_review_view,
)
from .ports.inbound import ExportWavPort
from .ports.outbound import (
    KeeperWriter,
    RubricReviewReader,
    RubricReviewWriter,
    SavedKeeperLookup,
    SavedTakeReviewLookup,
    TakeReviewLookup,
)
from .queries import GetFinalistsQuery, GetKeeperSelectionQuery
from .views import (
    ExportWavView,
    FinalistListView,
    KeeperSelectionView,
    RubricReviewView,
)


def _load_revision(
    lookup: TakeReviewLookup, reference: AudioRevisionRef
) -> tuple[Take, Arrangement]:
    try:
        return lookup.load(reference)
    except KeyError:
        raise TakeReviewInputNotFound(
            f"Audio revision {reference.revision!r} was not found for take {reference.take_id!r}."
        ) from None


class RecordRubricReview:
    def __init__(
        self,
        takes: TakeReviewLookup,
        blind_reviews: SavedTakeReviewLookup,
        reviews: RubricReviewWriter,
    ) -> None:
        self._takes = takes
        self._blind_reviews = blind_reviews
        self._reviews = reviews

    def __call__(self, command: RecordRubricReviewCommand) -> RubricReviewView:
        take, arrangement = _load_revision(self._takes, command.audio_revision)
        review = RubricReview.create(
            take=take,
            arrangement=arrangement,
            audio_revision=command.audio_revision,
            rubric=ProducerRubric(
                command.rubric_name, command.rubric_revision, command.criteria
            ),
            eligible=command.eligible,
            score=command.score,
            reason=command.reason,
            full_mix_heard=command.full_mix_heard,
            joins_heard=command.joins_heard,
            blind_review=self._blind_review(command.blind_review_id),
        )
        self._reviews.save_review(review)
        return to_rubric_review_view(review)

    def _blind_review(self, review_id: str | None) -> TakeReview | None:
        if review_id is None:
            return None
        review = self._blind_reviews.find(review_id)
        if review is None:
            raise TakeReviewInputNotFound(f"Blind review {review_id!r} was not found.")
        return review


class GetFinalists:
    def __init__(self, takes: TakeReviewLookup, reviews: RubricReviewReader) -> None:
        self._takes = takes
        self._reviews = reviews

    def __call__(self, query: GetFinalistsQuery) -> FinalistListView:
        _, arrangement = _load_revision(self._takes, query.audio_revision)
        passage = arrangement.song_passage
        rubric = next(
            (
                rubric
                for rubric in self._reviews.list_rubrics(passage)
                if (rubric.name, rubric.revision)
                == (query.rubric_name, query.rubric_revision)
            ),
            None,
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
        takes: TakeReviewLookup,
        reviews: RubricReviewReader,
        keepers: SavedKeeperLookup,
    ) -> None:
        self._takes = takes
        self._reviews = reviews
        self._keepers = keepers

    def __call__(self, query: GetKeeperSelectionQuery) -> KeeperSelectionView:
        _, arrangement = _load_revision(self._takes, query.audio_revision)
        passage = arrangement.song_passage
        rubrics = self._reviews.list_rubrics(passage)
        keeper = self._keepers.find_keeper(passage)
        return KeeperSelectionView(
            tuple(to_producer_rubric_view(rubric) for rubric in rubrics),
            to_finalist_list_view(keeper) if keeper is not None else None,
        )


class ChooseKeeper:
    def __init__(
        self,
        takes: TakeReviewLookup,
        reviews: RubricReviewReader,
        keepers: KeeperWriter,
    ) -> None:
        self._takes = takes
        self._reviews = reviews
        self._keepers = keepers

    def __call__(self, command: ChooseKeeperCommand) -> FinalistListView:
        _, arrangement = _load_revision(self._takes, command.audio_revision)
        if not command.review_ids:
            raise ValueError("Choose a keeper from a list of finalists.")
        reviews = tuple(
            self._require_review(review_id) for review_id in command.review_ids
        )
        first_review, *_ = reviews
        finalists = FinalistList.create(
            arrangement.song_passage, first_review.rubric, reviews, len(reviews)
        )
        ranked_ids = tuple(review.review_id for review in finalists.finalists)
        if ranked_ids == command.review_ids:
            selected = finalists.choose_keeper(command.audio_revision)
            self._keepers.save_keeper(selected)
            return to_finalist_list_view(selected)
        raise ValueError(
            "The saved choice must use the list of finalists in its displayed order."
        )

    def _require_review(self, review_id: str) -> RubricReview:
        review = self._reviews.find_review(review_id)
        if review is None:
            raise TakeReviewInputNotFound(f"Rubric review {review_id!r} was not found.")
        return review


class ExportKeeper:
    def __init__(
        self, takes: TakeReviewLookup, keepers: SavedKeeperLookup, export: ExportWavPort
    ) -> None:
        self._takes = takes
        self._keepers = keepers
        self._export = export

    def __call__(self, command: ExportKeeperCommand) -> ExportWavView:
        _, arrangement = _load_revision(self._takes, command.audio_revision)
        finalists = self._keepers.find_keeper(arrangement.song_passage)
        if finalists is None or finalists.keeper is None:
            raise TakeReviewInputNotFound(
                "Choose a keeper for this song passage before exporting."
            )
        if (
            command.expected_keeper is not None
            and finalists.keeper != command.expected_keeper
        ):
            raise TakeReviewInputNotFound(
                "The saved keeper changed. Reopen keeper selection before exporting."
            )
        return self._export(ExportWavCommand(finalists.keeper, command.destination))
