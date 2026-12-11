from dataclasses import dataclass, replace
from itertools import pairwise
from uuid import uuid4

from .rubric_review import ProducerRubric, RubricReview
from .scripture import SongPassage
from .take import AudioRevisionRef


@dataclass(frozen=True)
class FinalistList:
    """The ordered shortlist and the producer's selection from that comparison."""

    list_id: str
    song_passage: SongPassage
    rubric: ProducerRubric
    finalists: tuple[RubricReview, ...]
    keeper: AudioRevisionRef | None

    def __post_init__(self) -> None:
        _require_comparable(self.song_passage, self.rubric, self.finalists)
        scores = tuple(_score(review) for review in self.finalists)
        if any(left < right for left, right in pairwise(scores)):
            raise ValueError("Finalists must be ordered by descending score.")
        takes: set[str] = set()
        for review in self.finalists:
            take_id = review.audio_revision.take_id
            if take_id in takes:
                raise ValueError("A take can occupy only one finalist slot.")
            takes.add(take_id)
        revisions = {review.audio_revision for review in self.finalists}
        if self.keeper is not None and self.keeper not in revisions:
            raise ValueError(
                "Choose a keeper from the exact audio revisions on the finalist list."
            )

    @classmethod
    def create(
        cls,
        song_passage: SongPassage,
        rubric: ProducerRubric,
        reviews: tuple[RubricReview, ...],
        count: int = 3,
    ) -> "FinalistList":
        if count < 1:
            raise ValueError("Request at least one finalist slot.")
        _require_comparable(song_passage, rubric, reviews)
        ranked = sorted(
            (review for review in reviews if review.eligible), key=_score, reverse=True
        )
        by_take: dict[str, RubricReview] = {}
        for review in ranked:
            by_take.setdefault(review.audio_revision.take_id, review)
        return cls(
            uuid4().hex, song_passage, rubric, tuple(by_take.values())[:count], None
        )

    def choose_keeper(self, audio_revision: AudioRevisionRef) -> "FinalistList":
        return replace(self, keeper=audio_revision)

    @classmethod
    def reconstitute(
        cls,
        list_id: str,
        song_passage: SongPassage,
        rubric: ProducerRubric,
        finalists: tuple[RubricReview, ...],
        keeper: AudioRevisionRef | None,
    ) -> "FinalistList":
        return cls(list_id, song_passage, rubric, finalists, keeper)


def _require_comparable(
    song_passage: SongPassage,
    rubric: ProducerRubric,
    reviews: tuple[RubricReview, ...],
) -> None:
    for review in reviews:
        if review.song_passage != song_passage or review.rubric != rubric:
            raise ValueError(
                "Compare reviews for the same song passage and rubric revision."
            )


def _score(review: RubricReview) -> int:
    if review.score is None:
        raise ValueError("An ineligible recording cannot be a finalist.")
    return review.score
