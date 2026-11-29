"""Requests that save take review evidence."""

from dataclasses import dataclass

from bible_music.domain.take import AudioRevisionRef
from bible_music.domain.take_review import ListenerObservation


@dataclass(frozen=True)
class SaveTakeReviewCommand:
    review_id: str
    audio_revision: AudioRevisionRef
    observation: ListenerObservation
