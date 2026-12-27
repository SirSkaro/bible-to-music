from dataclasses import dataclass, replace
from uuid import uuid4

from .arrangement import ArrangementRevision


@dataclass(frozen=True)
class AudioRevisionRef:
    """The take identity and key of one exact audio revision."""

    take_id: str
    revision: str


@dataclass(frozen=True)
class Repair:
    """The edited mix's parent and the timeline on which to audition its joins."""

    parent: AudioRevisionRef
    duration_ms: int
    join_cues_ms: tuple[int, ...] = ()

    def __post_init__(self) -> None:
        if self.parent is None:
            raise ValueError("A repair needs a parent audio revision.")
        if self.duration_ms is None or self.duration_ms <= 0:
            raise ValueError("A repair needs a positive recording duration.")
        if any(not 0 <= cue < self.duration_ms for cue in self.join_cues_ms):
            raise ValueError("Join cues must be inside the repaired recording.")


@dataclass(frozen=True)
class AudioRevision:
    """One immutable recording in a take's lineage."""

    ref: AudioRevisionRef
    sha256: str
    repair: Repair | None = None


@dataclass(frozen=True)
class Take:
    """A tree of audio revisions rooted at the original, in registration order.

    Each repair has one earlier parent in this take. Following parents strictly
    decreases the registration position, so every path ends at the original.
    Two repairs can share a parent. Registration order distinguishes their
    histories even when the same parent links would allow either order.
    """

    arrangement_revision: ArrangementRevision
    original_audio: AudioRevision
    repairs: tuple[AudioRevision, ...] = ()

    def __post_init__(self) -> None:
        if self.original_audio.repair is not None:
            raise ValueError("The original audio revision cannot have a parent.")
        original = self.original_audio.ref
        registered = {original}
        for revision in self.repairs:
            if revision.ref.take_id != original.take_id:
                raise ValueError("A repair must belong to the same take.")
            if revision.ref in registered:
                raise ValueError("An audio revision must have a distinct identity.")
            if revision.repair is None or revision.repair.parent not in registered:
                raise ValueError(
                    "A repair needs a registered parent revision of the same take."
                )
            registered.add(revision.ref)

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
        repair = AudioRevision(
            reference, sha256, Repair(parent, duration_ms, join_cues_ms)
        )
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
