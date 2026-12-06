"""Requests for read-only take review use cases."""

from dataclasses import dataclass

from bible_music.domain.take import AudioRevisionRef
from bible_music.domain.take_review import ListenerObservation


@dataclass(frozen=True)
class AssessTakeQuery:
    review_id: str
    audio_revision: AudioRevisionRef
    observation: ListenerObservation


@dataclass(frozen=True)
class GetSavedTakeReviewQuery:
    review_id: str


@dataclass(frozen=True)
class GetImportedTakeQuery:
    take_id: str
