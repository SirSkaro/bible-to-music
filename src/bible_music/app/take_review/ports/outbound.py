from typing import Optional, Protocol

from bible_music.domain.arrangement import Arrangement
from bible_music.domain.take import AudioRevisionRef, Take
from bible_music.domain.take_review import ObservedWord, TakeReview


class TakeImportSource(Protocol):
    def read(self, manifest_path: str) -> tuple[AudioRevisionRef, Arrangement, str]:
        """Read the arrangement and verify the original audio revision and its location."""
        ...


class ImportedTakeStore(Protocol):
    def register(self, take: Take, arrangement: Arrangement, wav_location: str) -> None:
        """Atomically record an original take and its immutable arrangement."""
        ...


class ImportedTakeLookup(Protocol):
    def find_take(self, take_id: str) -> Take:
        """Read a registered take or raise KeyError."""
        ...


class VerifiedTakeAudio(Protocol):
    def read_audio(self, audio_revision: AudioRevisionRef) -> bytes:
        """Read the bytes of this exact audio revision."""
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


class TakeReviewStore(SavedTakeReviewLookup, Protocol):
    def save_if_absent(self, review: TakeReview) -> TakeReview:
        """Atomically record or return the review under its ID, or raise TakeReviewStorageError."""
        ...
