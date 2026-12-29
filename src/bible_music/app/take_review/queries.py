"""Requests for read-only take review use cases."""

from dataclasses import dataclass

from bible_music.domain.production_deletion import SongPassageRetention
from bible_music.domain.scripture import SongPassage
from bible_music.domain.take import AudioRevisionRef


@dataclass(frozen=True)
class BrowseExistingTakesQuery:
    saved_song_passages: frozenset[SongPassage]


@dataclass(frozen=True)
class BrowseSongPassageTakesQuery:
    song_passage: SongPassage


@dataclass(frozen=True)
class GetRecordingStorageQuery:
    """Report the workspace's recording usage, limit, and free disk space."""


@dataclass(frozen=True)
class PreviewTakeDeletionQuery:
    take_id: str


@dataclass(frozen=True)
class PreviewSongPassageCleanupQuery:
    song_passage: SongPassage
    retention: SongPassageRetention


@dataclass(frozen=True)
class GetSavedTakeReviewQuery:
    review_id: str


@dataclass(frozen=True)
class GetAuditionAudioQuery:
    audio_revision: AudioRevisionRef


@dataclass(frozen=True)
class ListSavedTakeReviewsQuery:
    audio_revision: AudioRevisionRef


@dataclass(frozen=True)
class GetTakeQuery:
    take_id: str


@dataclass(frozen=True)
class GetAudioRevisionQuery:
    audio_revision: AudioRevisionRef


@dataclass(frozen=True)
class GetKeeperSelectionQuery:
    song_passage: SongPassage


@dataclass(frozen=True)
class GetFinalistsQuery:
    song_passage: SongPassage
    rubric_name: str
    rubric_revision: str
    count: int = 3


@dataclass(frozen=True)
class ListPendingReviewsQuery:
    """Find registered originals still awaiting their requested blind review."""
