"""Requests for read-only take review use cases."""

from dataclasses import dataclass

from bible_music.domain.scripture import PassagePlanRevision, SongPassage
from bible_music.domain.take import AudioRevisionRef


@dataclass(frozen=True)
class BrowseTakesQuery:
    """List registered takes grouped by song passage."""

    song_passage: SongPassage | None = None
    exclude_song_passages: frozenset[SongPassage] = frozenset()


@dataclass(frozen=True)
class GetRecordingStorageQuery:
    """Report the workspace's recording usage, limit, and free disk space."""


@dataclass(frozen=True)
class PreviewTakeDeletionQuery:
    take_id: str


@dataclass(frozen=True)
class PreviewPassagePlanDeletionQuery:
    plan_revision: PassagePlanRevision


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
    audio_revision: str | None = None


@dataclass(frozen=True)
class GetKeeperSelectionQuery:
    audio_revision: AudioRevisionRef


@dataclass(frozen=True)
class GetFinalistsQuery:
    audio_revision: AudioRevisionRef
    rubric_name: str
    rubric_revision: str
    count: int = 3
