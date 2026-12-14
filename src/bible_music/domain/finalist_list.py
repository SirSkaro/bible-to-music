from collections.abc import Iterable
from dataclasses import dataclass, replace
from itertools import pairwise
from uuid import uuid4

from .rubric_review import ProducerRubric, RubricReview
from .scripture import SongPassage
from .take import AudioRevisionRef


@dataclass(frozen=True)
class FinalistEntry:
    """The exact recording, review identity, and evidence used to rank a finalist."""

    review_id: str
    song_passage: SongPassage
    audio_revision: AudioRevisionRef
    rubric: ProducerRubric
    score: int
    reason: str

    def __post_init__(self) -> None:
        if (
            not isinstance(self.score, int)
            or isinstance(self.score, bool)
            or not 0 <= self.score <= 100
        ):
            raise ValueError("A finalist needs a whole-number score from 0 to 100.")
        if not self.reason.strip():
            raise ValueError("A finalist needs the reason for its rubric judgment.")


@dataclass(frozen=True)
class FinalistList:
    """The ordered shortlist and the producer's selection from that comparison."""

    list_id: str
    song_passage: SongPassage
    rubric: ProducerRubric
    finalists: tuple[FinalistEntry, ...]
    keeper: AudioRevisionRef | None

    def __post_init__(self) -> None:
        _require_comparable(
            self.song_passage,
            self.rubric,
            ((entry.song_passage, entry.rubric) for entry in self.finalists),
        )
        scores = (entry.score for entry in self.finalists)
        if any(left < right for left, right in pairwise(scores)):
            raise ValueError("Finalists must be ordered by descending score.")
        takes: set[str] = set()
        for entry in self.finalists:
            take_id = entry.audio_revision.take_id
            if take_id in takes:
                raise ValueError("A take can occupy only one finalist slot.")
            takes.add(take_id)
        revisions = {entry.audio_revision for entry in self.finalists}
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
        _require_comparable(
            song_passage,
            rubric,
            ((review.song_passage, review.rubric) for review in reviews),
        )
        entries = (
            FinalistEntry(
                review.review_id,
                review.song_passage,
                review.audio_revision,
                review.rubric,
                review.score,
                review.reason,
            )
            for review in reviews
            if review.score is not None
        )
        ranked = sorted(entries, key=lambda entry: entry.score, reverse=True)
        by_take: dict[str, FinalistEntry] = {}
        for entry in ranked:
            by_take.setdefault(entry.audio_revision.take_id, entry)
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
        finalists: tuple[FinalistEntry, ...],
        keeper: AudioRevisionRef | None,
    ) -> "FinalistList":
        return cls(list_id, song_passage, rubric, finalists, keeper)


def _require_comparable(
    song_passage: SongPassage,
    rubric: ProducerRubric,
    scopes: Iterable[tuple[SongPassage, ProducerRubric]],
) -> None:
    if any(scope != (song_passage, rubric) for scope in scopes):
        raise ValueError(
            "Compare reviews for the same song passage and rubric revision."
        )
