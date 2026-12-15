from dataclasses import dataclass
from datetime import UTC, datetime
from uuid import uuid4

from .arrangement import Arrangement, ArrangementRevision
from .scripture import SongPassage
from .take import AudioRevisionRef, Take
from .take_review import TakeReview, require_review_revisions


@dataclass(frozen=True)
class ProducerRubric:
    """The producer's eligibility and ranking criteria for comparable reviews."""

    name: str
    revision: str
    criteria: str

    def __post_init__(self) -> None:
        if not (self.name.strip() and self.revision.strip() and self.criteria.strip()):
            raise ValueError("Supply a rubric name, revision, and listening criteria.")


@dataclass(frozen=True)
class RubricReview:
    """The producer's assessment of a complete, exact recording."""

    review_id: str
    song_passage: SongPassage
    audio_revision: AudioRevisionRef
    arrangement_revision: ArrangementRevision
    rubric: ProducerRubric
    eligible: bool
    score: int | None
    reason: str
    blind_review_id: str | None
    created_at: datetime

    def __post_init__(self) -> None:
        if not self.reason.strip():
            raise ValueError("Record the reason for the rubric judgment.")
        if self.eligible:
            if (
                not isinstance(self.score, int)
                or isinstance(self.score, bool)
                or not 0 <= self.score <= 100
            ):
                raise ValueError(
                    "An eligible recording needs a whole-number score from 0 to 100."
                )
        elif self.score is not None:
            raise ValueError("An ineligible recording has no ranking score.")
        offset = self.created_at.utcoffset()
        if offset is None or offset.total_seconds():
            raise ValueError("The rubric review creation date must be in UTC.")

    @classmethod
    def create(
        cls,
        *,
        take: Take,
        arrangement: Arrangement,
        audio_revision: AudioRevisionRef,
        rubric: ProducerRubric,
        eligible: bool,
        score: int | None,
        reason: str,
        full_mix_heard: bool,
        joins_heard: bool = False,
        blind_review: TakeReview | None = None,
    ) -> "RubricReview":
        require_review_revisions(take, arrangement, audio_revision)
        if not full_mix_heard:
            raise ValueError("Audition the complete mix before saving a rubric review.")
        repair = take.audio_revision(audio_revision).repair
        if repair is not None and repair.join_cues_ms and not joins_heard:
            raise ValueError("Audition the repair joins before saving a rubric review.")
        if blind_review is not None and (
            blind_review.audio_revision != audio_revision
            or blind_review.arrangement_revision != arrangement.revision
        ):
            raise ValueError(
                "Cite a blind review of the same audio and arrangement revisions."
            )
        return cls(
            uuid4().hex,
            arrangement.song_passage,
            audio_revision,
            arrangement.revision,
            rubric,
            eligible,
            score,
            reason,
            blind_review.review_id if blind_review is not None else None,
            datetime.now(UTC),
        )

    @classmethod
    def reconstitute(
        cls,
        review_id: str,
        song_passage: SongPassage,
        audio_revision: AudioRevisionRef,
        arrangement_revision: ArrangementRevision,
        rubric: ProducerRubric,
        eligible: bool,
        score: int | None,
        reason: str,
        blind_review_id: str | None,
        created_at: datetime,
    ) -> "RubricReview":
        return cls(
            review_id,
            song_passage,
            audio_revision,
            arrangement_revision,
            rubric,
            eligible,
            score,
            reason,
            blind_review_id,
            created_at,
        )
