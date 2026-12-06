"""Requests that save take review evidence."""

from dataclasses import dataclass

from bible_music.domain.arrangement import ArrangementRevision
from bible_music.domain.take import AudioRevisionRef
from bible_music.domain.take_review import ListenerObservation


@dataclass(frozen=True)
class ImportTakeCommand:
    manifest_path: str


@dataclass(frozen=True)
class ListenToTakeCommand:
    audio_revision: AudioRevisionRef


@dataclass(frozen=True)
class SaveTakeReviewCommand:
    review_id: str
    audio_revision: AudioRevisionRef
    observation: ListenerObservation
    arrangement_revision: ArrangementRevision
    arrangement_digest: str | None
