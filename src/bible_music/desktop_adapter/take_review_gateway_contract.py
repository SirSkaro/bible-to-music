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


class Rubric(NamedTuple):
    name: str
    revision: str
    criteria: str


class RubricJudgment(NamedTuple):
    rubric: Rubric
    eligible: bool
    score: Optional[int]
    reason: str
    full_mix_heard: bool
    joins_heard: bool
    cite_blind_review: bool


class Finalist(NamedTuple):
    review_id: str
    take_id: str
    audio_revision: str
    score: int
    reason: str


class Finalists(NamedTuple):
    rubric: Rubric
    entries: tuple[Finalist, ...]
    keeper: Optional[Finalist]


class KeeperSelection(NamedTuple):
    rubrics: tuple[Rubric, ...]
    saved: Optional[Finalists]


class FinalistComparison(NamedTuple):
    finalists: Finalists
    selection: KeeperSelection


class TakeReviewGateway(Protocol):
    """Run one operation at a time and complete it on the presentation thread."""

    def listener_available(self) -> bool: ...

    def keepers_available(self) -> bool: ...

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

    def register_take(
        self,
        arrangement_id: str,
        arrangement_revision: str,
        source: str,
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

    def record_rubric_review(
        self,
        take: RegisteredTake,
        judgment: RubricJudgment,
        blind_review_id: Optional[str],
        on_success: Callable[[Rubric], None],
        on_error: Callable[[str], None],
    ) -> None: ...

    def get_keeper_selection(
        self,
        take: RegisteredTake,
        on_success: Callable[[KeeperSelection], None],
        on_error: Callable[[str], None],
    ) -> None: ...

    def compare_finalists(
        self,
        take: RegisteredTake,
        rubric_name: str,
        rubric_revision: str,
        count: int,
        on_success: Callable[[FinalistComparison], None],
        on_error: Callable[[str], None],
    ) -> None: ...

    def audition_finalist(
        self,
        finalist: Finalist,
        cached_audio: Optional[AuditionAudio],
        on_success: Callable[[AudioLoad], None],
        on_error: Callable[[str], None],
    ) -> None: ...

    def choose_keeper(
        self,
        finalist: Finalist,
        review_ids: tuple[str, ...],
        on_success: Callable[[Finalists], None],
        on_error: Callable[[str], None],
    ) -> None: ...

    def export_keeper(
        self,
        take: RegisteredTake,
        keeper: Finalist,
        destination: str,
        on_success: Callable[[str], None],
        on_error: Callable[[str], None],
    ) -> None: ...


class AudioPlayback(Protocol):
    def play(self, wav: bytes, window: Optional[AuditionWindow]) -> None: ...

    def stop(self) -> None: ...

    def on_error(self, report: Callable[[str], None]) -> None: ...
