from bible_music.domain.rubric_review import ProducerRubric, RubricReview
from bible_music.domain.take_review import TakeReview

from .commands import RecordRubricReviewCommand
from .errors import TakeReviewInputNotFound
from .mapping.rubric_review_view import to_rubric_review_view
from .ports.outbound import RubricReviewWriter, SavedTakeReviewLookup, TakeReviewLookup
from .views import RubricReviewView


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
        reference = command.audio_revision
        try:
            take, arrangement = self._takes.load(reference)
        except KeyError:
            raise TakeReviewInputNotFound(
                f"Audio revision {reference.revision!r} was not found for take {reference.take_id!r}."
            ) from None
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
