from dataclasses import dataclass, replace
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
    parent: AudioRevisionRef | None = None
    join_cues_ms: tuple[int, ...] = ()
    duration_ms: int | None = None

    def __post_init__(self) -> None:
        duration = self.duration_ms
        if self.parent is None:
            if self.join_cues_ms:
                raise ValueError("Only a repair can have join cues.")
        elif duration is None or duration <= 0:
            raise ValueError("A repair needs a positive recording duration.")
        elif any(not 0 <= cue < duration for cue in self.join_cues_ms):
            raise ValueError("Join cues must be inside the repaired recording.")


@dataclass(frozen=True)
class Take:
    arrangement_revision: ArrangementRevision
    original_audio: AudioRevision
    repairs: tuple[AudioRevision, ...] = ()

    def __post_init__(self) -> None:
        if self.original_audio.parent is not None:
            raise ValueError("The original audio revision cannot have a parent.")
        original = self.original_audio.ref
        registered = {original}
        for repair in self.repairs:
            if repair.ref.take_id != original.take_id:
                raise ValueError("A repair must belong to the same take.")
            if repair.ref in registered:
                raise ValueError("An audio revision must have a distinct identity.")
            if repair.parent not in registered:
                raise ValueError(
                    "A repair needs a registered parent revision of the same take."
                )
            registered.add(repair.ref)

    @property
    def revisions(self) -> tuple[AudioRevision, ...]:
        return (self.original_audio, *self.repairs)

    def audio_revision(self, ref: AudioRevisionRef) -> AudioRevision:
        for revision in self.revisions:
            if revision.ref == ref:
                return revision
        raise KeyError(ref)

    def record_repair(
        self,
        parent: AudioRevisionRef,
        sha256: str,
        duration_ms: int,
        join_cues_ms: tuple[int, ...],
    ) -> "Take":
        reference = AudioRevisionRef(self.original_audio.ref.take_id, uuid4().hex)
        repair = AudioRevision(reference, sha256, parent, join_cues_ms, duration_ms)
        return replace(self, repairs=(*self.repairs, repair))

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
        repairs: tuple[AudioRevision, ...] = (),
    ) -> "Take":
        ref = AudioRevisionRef(take_id, audio_revision)
        return cls(arrangement_revision, AudioRevision(ref, sha256), repairs)
