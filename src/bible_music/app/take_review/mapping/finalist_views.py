from bible_music.domain.finalist_list import FinalistList
from bible_music.domain.rubric_review import ProducerRubric, RubricReview

from ..views import FinalistListView, ProducerRubricView, RubricReviewView


def to_producer_rubric_view(rubric: ProducerRubric) -> ProducerRubricView:
    return ProducerRubricView(rubric.name, rubric.revision, rubric.criteria)


def to_rubric_review_view(review: RubricReview) -> RubricReviewView:
    return RubricReviewView(
        review_id=review.review_id,
        take_id=review.audio_revision.take_id,
        audio_revision=review.audio_revision.revision,
        arrangement_id=review.arrangement_revision.arrangement_id,
        arrangement_revision=review.arrangement_revision.revision,
        rubric=to_producer_rubric_view(review.rubric),
        eligible=review.eligible,
        score=review.score,
        reason=review.reason,
        blind_review_id=review.blind_review_id,
        created_at=review.created_at.isoformat(),
    )


def to_finalist_list_view(finalists: FinalistList) -> FinalistListView:
    reviews = {
        review.audio_revision: to_rubric_review_view(review)
        for review in finalists.finalists
    }
    return FinalistListView(
        to_producer_rubric_view(finalists.rubric),
        tuple(reviews.values()),
        reviews[finalists.keeper] if finalists.keeper is not None else None,
    )
