from typing import Optional, Protocol

from bible_music.domain.arrangement import Arrangement
from bible_music.domain.scripture import SongPassage
from bible_music.domain.take import AudioRevision, AudioRevisionRef, Take
from bible_music.domain.take_review import (
    EvidenceSource,
    ObservedWord,
    ReviewOutcome,
    TakeReview,
)


class RegisteredTakeCatalog(Protocol):
    def list_registered_takes(self) -> tuple[tuple[SongPassage, Take], ...]:
        """List registered takes and their song passages in display order."""
        ...


class TakeLookup(Protocol):
    def find_take_with_arrangement(self, take_id: str) -> tuple[Take, Arrangement]:
        """Read a registered take and its exact arrangement or raise KeyError."""
        ...


class VerifiedTakeAudio(Protocol):
    def read_audio(self, audio_revision: AudioRevisionRef) -> bytes:
        """Read the exact audio revision or raise TakeAudioUnavailable."""
        ...


class WavExporter(Protocol):
    def export_wav(self, audio: bytes, destination: str) -> None:
        """Write the supplied verified WAV bytes at the specified path."""
        ...


class RepairWavReader(Protocol):
    def read(self, source: str) -> tuple[bytes, int]:
        """Read the local WAV and its duration in milliseconds."""
        ...


class TakeRepairWriter(Protocol):
    def record_repair(self, revision: AudioRevision, wav: bytes) -> None:
        """Atomically store a repair and the verified complete recording."""
        ...


class BlindListener(Protocol):
    def listen(
        self, audio: bytes, neutral_id: str
    ) -> tuple[str, tuple[ObservedWord, ...]]:
        """Return listener provenance and ordered words heard in the full mix."""
        ...


class TakeReviewLookup(Protocol):
    def load(self, audio_revision: AudioRevisionRef) -> tuple[Take, Arrangement]:
        """Read the exact take and arrangement or raise KeyError."""
        ...


class SavedTakeReviewLookup(Protocol):
    def find(self, review_id: str) -> Optional[TakeReview]:
        """Read a review, return None for an unknown ID, or raise TakeReviewStorageError."""
        ...


class SavedTakeReviewHistory(Protocol):
    def list_for_revision(
        self, audio_revision: AudioRevisionRef
    ) -> tuple[tuple[str, str, EvidenceSource, ReviewOutcome, str], ...]:
        """Read summaries newest first, with ties by review ID.

        Creation dates are UTC ISO 8601 text.
        """
        ...


class TakeReviewStore(SavedTakeReviewLookup, Protocol):
    def save_if_absent(self, review: TakeReview) -> TakeReview:
        """Atomically record or return the review under its ID, or raise TakeReviewStorageError."""
        ...
