"""Facts and capabilities consumed by the take review presenter."""

from __future__ import annotations

from collections.abc import Callable
from enum import StrEnum
from typing import NamedTuple, Optional, Protocol


class SongPassageReference(NamedTuple):
    plan_id: str
    plan_revision: str
    edition: str
    source_start: int
    source_stop: int


class SongPassageTakes(NamedTuple):
    song_passage: SongPassageReference
    take_ids: tuple[str, ...]


class RetainedTakes(StrEnum):
    SAVED_FINALISTS = "Keep the saved finalists’ takes"
    KEEPER = "Keep the keeper’s take"


class SongPassageCleanupResult(NamedTuple):
    removed_take_ids: tuple[str, ...]
    status: str


class PlacementOrigin(StrEnum):
    FIRST_USE = "first_use"
    REPEAT = "repeat"
    ECHO = "echo"
    REFRAIN = "refrain"


class ArrangementPlacement(NamedTuple):
    section: str
    voice: str
    words: tuple[str, ...]
    origin: PlacementOrigin
    echo_of: Optional[int] = None
    overlaps_with: Optional[int] = None


class AudioRevision(NamedTuple):
    revision: str
    parent_revision: Optional[str]
    join_cues_ms: tuple[int, ...]
    duration_ms: Optional[int]


class AudioRevisionReference(NamedTuple):
    take_id: str
    revision: str


class ArrangementRevisionReference(NamedTuple):
    arrangement_id: str
    revision: str


class PerformanceReference(NamedTuple):
    audio: AudioRevisionReference
    arrangement: ArrangementRevisionReference


class Generation(NamedTuple):
    run_id: str
    operation_id: str
    generator: str
    lyrics: str
    settings: str
    approved_prompt: str
    sent_prompt: Optional[str]


class RegisteredTake(NamedTuple):
    take_id: str
    audio_revision: str
    arrangement_id: str
    arrangement_revision: str
    placements: tuple[ArrangementPlacement, ...]
    song_passage: SongPassageReference
    audio_revisions: tuple[AudioRevision, ...] = ()
    generation: Optional[Generation] = None

    @property
    def performance(self) -> PerformanceReference:
        return PerformanceReference(
            AudioRevisionReference(self.take_id, self.audio_revision),
            ArrangementRevisionReference(
                self.arrangement_id, self.arrangement_revision
            ),
        )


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
    investigation: str
    observed_words: tuple[str, ...] = ()
    unresolved: bool = False
    voices: tuple[str, ...] = ()


class CriterionAssessment(NamedTuple):
    criterion: str
    judgment: str
    reason: str


class Screening(NamedTuple):
    rubric_name: str
    rubric_revision: str
    assessments: tuple[CriterionAssessment, ...]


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
    screening: Screening

    @property
    def performance(self) -> PerformanceReference:
        return PerformanceReference(
            AudioRevisionReference(self.take_id, self.audio_revision),
            ArrangementRevisionReference(
                self.arrangement_id, self.arrangement_revision
            ),
        )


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

    @property
    def recording(self) -> AudioRevisionReference:
        return AudioRevisionReference(self.take_id, self.audio_revision)


class Finalists(NamedTuple):
    rubric: Rubric
    entries: tuple[Finalist, ...]


class SavedKeeper(NamedTuple):
    shortlist: Finalists
    keeper: Finalist


class KeeperSelection(NamedTuple):
    rubrics: tuple[Rubric, ...]
    saved: Optional[SavedKeeper]


class FinalistComparison(NamedTuple):
    finalists: Finalists
    selection: KeeperSelection


class TakeReviewGateway(Protocol):
    """Run one operation at a time and complete it on the presentation thread."""

    def listener_available(self) -> bool: ...

    def browse_takes(
        self,
        on_success: Callable[[tuple[SongPassageTakes, ...]], None],
        on_error: Callable[[str], None],
    ) -> None: ...

    def delete_take(
        self,
        take_id: str,
        confirm: Callable[[str, str], bool],
        on_success: Callable[[bool], None],
        on_error: Callable[[str], None],
    ) -> None: ...

    def clean_up_song_passage(
        self,
        passage: SongPassageReference,
        retention: RetainedTakes,
        confirm: Callable[[str, str], bool],
        on_success: Callable[[SongPassageCleanupResult], None],
        on_error: Callable[[str], None],
    ) -> None: ...

    def open_take(
        self,
        take_id: str,
        cached_audio: Optional[AuditionAudio],
        on_success: Callable[[OpenedTake], None],
        on_error: Callable[[str], None],
    ) -> None: ...

    def open_audio_revision(
        self,
        take_id: str,
        audio_revision: str,
        cached_audio: Optional[AuditionAudio],
        on_success: Callable[[OpenedTake], None],
        on_error: Callable[[str], None],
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


class KeeperGateway(Protocol):
    """Complete the keeper pane's operations on the presentation thread."""

    def keepers_available(self) -> bool: ...

    def record_rubric_review(
        self,
        recording: AudioRevisionReference,
        judgment: RubricJudgment,
        blind_review_id: Optional[str],
        on_success: Callable[[Rubric], None],
        on_error: Callable[[str], None],
    ) -> None: ...

    def get_keeper_selection(
        self,
        passage: SongPassageReference,
        on_success: Callable[[KeeperSelection], None],
        on_error: Callable[[str], None],
    ) -> None: ...

    def compare_finalists(
        self,
        passage: SongPassageReference,
        rubric_name: str,
        rubric_revision: str,
        count: int,
        on_success: Callable[[FinalistComparison], None],
        on_error: Callable[[str], None],
    ) -> None: ...

    def audition_audio_revision(
        self,
        recording: AudioRevisionReference,
        cached_audio: Optional[AuditionAudio],
        on_success: Callable[[AudioLoad], None],
        on_error: Callable[[str], None],
    ) -> None: ...

    def choose_keeper(
        self,
        passage: SongPassageReference,
        recording: AudioRevisionReference,
        review_ids: tuple[str, ...],
        on_success: Callable[[SavedKeeper], None],
        on_error: Callable[[str], None],
    ) -> None: ...

    def export_keeper(
        self,
        passage: SongPassageReference,
        keeper: AudioRevisionReference,
        destination: str,
        on_success: Callable[[str], None],
        on_error: Callable[[str], None],
    ) -> None: ...


class AudioPlayback(Protocol):
    def play(self, wav: bytes, window: Optional[AuditionWindow]) -> None: ...

    def stop(self) -> None: ...

    def on_error(self, report: Callable[[str], None]) -> None: ...
