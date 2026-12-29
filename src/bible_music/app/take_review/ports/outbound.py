from typing import Optional, Protocol

from bible_music.domain.arrangement import Arrangement
from bible_music.domain.finalist_list import KeeperSelection
from bible_music.domain.generation_request import GenerationRequest
from bible_music.domain.production_deletion import (
    DeletionImpact,
    SongPassageCleanupImpact,
    SongPassageRetention,
)
from bible_music.domain.recording_storage import (
    RecordingLimit,
    WorkspaceRecordingStorage,
)
from bible_music.domain.rubric_review import ProducerRubric, RubricReview
from bible_music.domain.scripture import SongPassage
from bible_music.domain.take import AudioRevision, AudioRevisionRef, Take
from bible_music.domain.take_review import (
    EvidenceSource,
    ObservedWord,
    ReviewOutcome,
    TakeReview,
)


class RegisteredTakeCatalog(Protocol):
    def list_registered_takes(self) -> tuple[tuple[SongPassage, str], ...]:
        """List the identities of registered takes and their song passages in display order."""
        ...


class SongPassageTakeCatalog(Protocol):
    def list_take_ids_for_song_passage(self, passage: SongPassage) -> tuple[str, ...]:
        """List the identities of takes registered for the exact song passage."""
        ...


class TakeGeneration(Protocol):
    def generation_for_take(
        self, take_id: str
    ) -> tuple[str, str, GenerationRequest] | None:
        """Return run, operation and input for a generated take."""
        ...


class TakeLookup(TakeGeneration, Protocol):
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


class RecordingStorageReader(Protocol):
    def read_recording_storage(self) -> WorkspaceRecordingStorage: ...


class RecordingLimitWriter(Protocol):
    def set_recording_limit(
        self, limit: RecordingLimit
    ) -> WorkspaceRecordingStorage: ...


class TakeDeletionPreview(Protocol):
    def preview_take_deletion(self, take_id: str) -> DeletionImpact: ...


class TakeDeletionWriter(Protocol):
    def delete_take(self, take_id: str) -> DeletionImpact:
        """Remove the take and its dependent data atomically."""
        ...


class SongPassageCleanupPreview(Protocol):
    def preview_song_passage_cleanup(
        self, song_passage: SongPassage, retention: SongPassageRetention
    ) -> SongPassageCleanupImpact: ...


class SongPassageCleanupWriter(Protocol):
    def clean_up_song_passage(
        self,
        song_passage: SongPassage,
        retention: SongPassageRetention,
        expected_shortlist_id: str,
    ) -> DeletionImpact:
        """Remove other takes and preserve the keeper in one transaction."""
        ...


class WorkspaceDiskSpace(Protocol):
    def free_bytes(self) -> Optional[int]: ...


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


class AudioRevisionLookup(TakeReviewLookup, TakeGeneration, Protocol):
    """Open a recording with the original performance request."""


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


class RubricReviewWriter(Protocol):
    def save_review(self, review: RubricReview) -> None: ...


class ReviewedRubricCatalog(Protocol):
    def list_rubrics(self, song_passage: SongPassage) -> tuple[ProducerRubric, ...]: ...


class RubricComparisonReader(Protocol):
    def find_rubric(
        self, song_passage: SongPassage, name: str, revision: str
    ) -> ProducerRubric | None: ...

    def current_reviews(
        self, song_passage: SongPassage, rubric: ProducerRubric
    ) -> tuple[RubricReview, ...]:
        """Read current judgments in original take and audio revision order."""
        ...


class RubricReviewLookup(Protocol):
    def find_review(self, review_id: str) -> RubricReview | None: ...


class KeeperSelectionWriter(Protocol):
    def save_keeper_selection(self, selection: KeeperSelection) -> None:
        """Save the chosen finalist and its shortlist together."""
        ...


class SavedKeeperSelectionLookup(Protocol):
    def find_keeper_selection(
        self, song_passage: SongPassage
    ) -> KeeperSelection | None:
        """Read the latest saved choice with its shortlist for the song passage."""
        ...


class SavedKeeperLookup(Protocol):
    def find_keeper(self, song_passage: SongPassage) -> AudioRevisionRef | None: ...


class AutomaticReviewStore(Protocol):
    def pending_originals(self) -> tuple[AudioRevisionRef, ...]: ...

    def complete_automatic_review(self, review: TakeReview) -> bool:
        """Save only if this exact original is still due after listening."""
        ...
