from dataclasses import dataclass
from uuid import uuid4

from .arrangement import ArrangementRevision


@dataclass(frozen=True)
class AudioRevisionRef:
    """The take identity and key of one exact audio revision."""

    take_id: str
    revision: str


@dataclass(frozen=True)
class Take:
    arrangement_revision: ArrangementRevision
    original_audio: AudioRevisionRef

    @classmethod
    def create(
        cls, arrangement_revision: ArrangementRevision, audio_revision: str
    ) -> "Take":
        return cls(arrangement_revision, AudioRevisionRef(uuid4().hex, audio_revision))

    @classmethod
    def reconstitute(
        cls,
        take_id: str,
        arrangement_revision: ArrangementRevision,
        audio_revision: str,
    ) -> "Take":
        return cls(arrangement_revision, AudioRevisionRef(take_id, audio_revision))
