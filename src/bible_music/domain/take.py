from dataclasses import dataclass
from uuid import uuid4

from .arrangement import ArrangementRevision


@dataclass(frozen=True)
class AudioRevisionRef:
    """The take identity and key of one exact audio revision."""

    take_id: str
    revision: str


@dataclass(frozen=True)
class AudioRevision:
    """One immutable recording in a take's lineage."""

    ref: AudioRevisionRef
    sha256: str


@dataclass(frozen=True)
class Take:
    arrangement_revision: ArrangementRevision
    original_audio: AudioRevision

    @classmethod
    def create(cls, arrangement_revision: ArrangementRevision, sha256: str) -> "Take":
        ref = AudioRevisionRef(uuid4().hex, uuid4().hex)
        return cls(arrangement_revision, AudioRevision(ref, sha256))

    @classmethod
    def reconstitute(
        cls,
        take_id: str,
        arrangement_revision: ArrangementRevision,
        audio_revision: str,
        sha256: str,
    ) -> "Take":
        ref = AudioRevisionRef(take_id, audio_revision)
        return cls(arrangement_revision, AudioRevision(ref, sha256))
