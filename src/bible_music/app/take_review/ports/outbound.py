from typing import Optional, Protocol

from bible_music.domain.arrangement import Arrangement
from bible_music.domain.take import AudioRevisionRef, Take
from bible_music.domain.take_review import TakeReview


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
