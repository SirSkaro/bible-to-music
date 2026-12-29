"""Commands for repairing and reviewing takes and exporting recordings."""

from dataclasses import dataclass

from bible_music.domain.production_deletion import SongPassageRetention
from bible_music.domain.scripture import SongPassage
from bible_music.domain.take import AudioRevisionRef


@dataclass(frozen=True)
class DeleteTakeCommand:
    take_id: str


@dataclass(frozen=True)
class CleanUpSongPassageCommand:
    song_passage: SongPassage
    retention: SongPassageRetention
    expected_shortlist_id: str


@dataclass(frozen=True)
class ListenToTakeCommand:
    audio_revision: AudioRevisionRef


@dataclass(frozen=True)
class SetRecordingLimitCommand:
    limit_bytes: int | None


@dataclass(frozen=True)
class RegisterRepairCommand:
    parent: AudioRevisionRef
    source: str
    join_cues_ms: tuple[int, ...]


@dataclass(frozen=True)
class ExportWavCommand:
    audio_revision: AudioRevisionRef
    destination: str


@dataclass(frozen=True)
class RecordRubricReviewCommand:
    audio_revision: AudioRevisionRef
    rubric_name: str
    rubric_revision: str
    criteria: str
    eligible: bool
    score: int | None
    reason: str
    full_mix_heard: bool
    joins_heard: bool
    blind_review_id: str | None = None


@dataclass(frozen=True)
class ChooseKeeperCommand:
    song_passage: SongPassage
    audio_revision: AudioRevisionRef
    review_ids: tuple[str, ...]


@dataclass(frozen=True)
class ExportKeeperCommand:
    song_passage: SongPassage
    expected_keeper: AudioRevisionRef
    destination: str


@dataclass(frozen=True)
class ResumeAutomaticReviewCommand:
    audio_revision: AudioRevisionRef
