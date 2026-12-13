from dataclasses import dataclass

from .arrangement import ArrangementRevision
from .take import AudioRevisionRef


@dataclass(frozen=True)
class DeletionImpact:
    """The production data affected by deleting a take or passage plan."""

    take_ids: tuple[str, ...]
    audio_revisions: tuple[AudioRevisionRef, ...]
    removed_arrangements: tuple[ArrangementRevision, ...]
    retained_arrangements: tuple[ArrangementRevision, ...]
    blind_review_ids: tuple[str, ...]
    rubric_review_ids: tuple[str, ...]
    finalist_list_ids: tuple[str, ...]
    encoded_recording_bytes_to_remove: int
