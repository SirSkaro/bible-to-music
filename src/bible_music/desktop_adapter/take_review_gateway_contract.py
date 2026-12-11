"""Facts and capabilities consumed by the take review presenter."""

from __future__ import annotations

from collections.abc import Callable
from typing import NamedTuple, Optional, Protocol


class SongPassageTakes(NamedTuple):
    plan_id: str
    plan_revision: str
    edition: str
    source_start: int
    source_stop: int
    take_ids: tuple[str, ...]


class ArrangementPlacement(NamedTuple):
    section: str
    voice: str
    words: tuple[str, ...]
    repeat: bool
    echo_of: Optional[int] = None
    overlaps_with: Optional[int] = None


class AudioRevision(NamedTuple):
    revision: str
    parent_revision: Optional[str]
    join_cues_ms: tuple[int, ...]
    duration_ms: Optional[int]


class RegisteredTake(NamedTuple):
    take_id: str
    audio_revision: str
    arrangement_id: str
    arrangement_revision: str
    placements: tuple[ArrangementPlacement, ...]
    audio_revisions: tuple[AudioRevision, ...] = ()


class ReviewSummary(NamedTuple):
    review_id: str
    listener: str
    evidence_source: str
    outcome: str
    created_at: str


class AuditionWindow(NamedTuple):
    start_ms: int
    end_ms: int
    precision: str


class Finding(NamedTuple):
    expected_words: tuple[str, ...]
    placement_indexes: tuple[int, ...]
    audition_window: Optional[AuditionWindow]
    observed_words: tuple[str, ...] = ()
    unresolved: bool = False
    voices: tuple[str, ...] = ()


class SavedReview(NamedTuple):
    review_id: str
    take_id: str
    audio_revision: str
    arrangement_id: str
    arrangement_revision: str
    listener: str
    evidence_source: str
    outcome: str
    findings: tuple[Finding, ...]
    observed_words: tuple[str, ...]


class AuditionAudio(NamedTuple):
    take_id: str
    audio_revision: str
    wav: bytes


class AudioLoad(NamedTuple):
    audio: Optional[AuditionAudio]
    error: str = ""


class OpenedTake(NamedTuple):
    take: RegisteredTake
    history: tuple[ReviewSummary, ...]
    audio: AudioLoad


class OpenedReview(NamedTuple):
    review: SavedReview
    audio: AudioLoad


class SavedReviewResult(NamedTuple):
    opened_review: OpenedReview
    history: Optional[tuple[ReviewSummary, ...]]


class TakeReviewGateway(Protocol):
    """Run one operation at a time and complete it on the presentation thread."""

    def listener_available(self) -> bool: ...

    def browse_takes(
        self,
        on_success: Callable[[tuple[SongPassageTakes, ...]], None],
        on_error: Callable[[str], None],
    ) -> None: ...

    def open_take(
        self,
        take_id: str,
        cached_audio: Optional[AuditionAudio],
        on_success: Callable[[OpenedTake], None],
        on_error: Callable[[str], None],
        audio_revision: Optional[str] = None,
    ) -> None: ...

    def register_repair(
        self,
        take_id: str,
        parent_revision: str,
        source: str,
        join_cues_ms: tuple[int, ...],
        on_success: Callable[[OpenedTake], None],
        on_error: Callable[[str], None],
    ) -> None: ...

    def open_saved_review(
        self,
        review_id: str,
        cached_audio: Optional[AuditionAudio],
        on_success: Callable[[OpenedReview], None],
        on_error: Callable[[str], None],
    ) -> None: ...

    def review_take(
        self,
        take_id: str,
        audio_revision: str,
        cached_audio: Optional[AuditionAudio],
        on_success: Callable[[SavedReviewResult], None],
        on_error: Callable[[str], None],
    ) -> None: ...

    def export_wav(
        self,
        take_id: str,
        audio_revision: str,
        destination: str,
        on_success: Callable[[str], None],
        on_error: Callable[[str], None],
    ) -> None: ...


class AudioPlayback(Protocol):
    def play(self, wav: bytes, window: Optional[AuditionWindow]) -> None: ...

    def stop(self) -> None: ...

    def on_error(self, report: Callable[[str], None]) -> None: ...
