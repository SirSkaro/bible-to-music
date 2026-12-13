"""Immutable results for callers of the application use cases."""

from dataclasses import dataclass
from enum import StrEnum

from bible_music.app.view_validation import View


@dataclass(frozen=True)
class SongPassageTakesView(View):
    plan_id: str
    plan_revision: str
    edition: str
    source_start: int
    source_stop: int
    take_ids: tuple[str, ...]


@dataclass(frozen=True)
class BrowseTakesView(View):
    passages: tuple[SongPassageTakesView, ...]


@dataclass(frozen=True)
class PassageRecordingUsageView(View):
    plan_id: str
    plan_revision: str
    used_bytes: int


@dataclass(frozen=True)
class RecordingStorageView(View):
    used_bytes: int
    limit_bytes: int | None
    remaining_bytes: int | None
    overage_bytes: int
    free_disk_bytes: int | None
    passage_plans: tuple[PassageRecordingUsageView, ...]


@dataclass(frozen=True)
class ArrangementRevisionView(View):
    arrangement_id: str
    revision: str


@dataclass(frozen=True)
class TakeAudioReferenceView(View):
    take_id: str
    revision: str


@dataclass(frozen=True)
class DeletionImpactView(View):
    take_ids: tuple[str, ...]
    audio_revisions: tuple[TakeAudioReferenceView, ...]
    removed_arrangements: tuple[ArrangementRevisionView, ...]
    retained_arrangements: tuple[ArrangementRevisionView, ...]
    blind_review_ids: tuple[str, ...]
    rubric_review_ids: tuple[str, ...]
    finalist_list_ids: tuple[str, ...]
    encoded_recording_bytes_to_remove: int


@dataclass(frozen=True)
class ArrangementPlacementView(View):
    section: str
    voice: str
    words: tuple[str, ...]
    repeat: bool
    echo_of: int | None = None
    overlaps_with: int | None = None


@dataclass(frozen=True)
class ArrangementView(View):
    placements: tuple[ArrangementPlacementView, ...]


@dataclass(frozen=True)
class AudioRevisionView(View):
    revision: str
    parent_revision: str | None
    join_cues_ms: tuple[int, ...]
    duration_ms: int | None


@dataclass(frozen=True)
class TakeView(View):
    take_id: str
    audio_revision: str
    arrangement_id: str
    arrangement_revision: str
    arrangement: ArrangementView
    audio_revisions: tuple[AudioRevisionView, ...] = ()


@dataclass(frozen=True)
class ExportWavView(View):
    take_id: str
    audio_revision: str
    destination: str


@dataclass(frozen=True)
class AuditionAudioView(View):
    take_id: str
    audio_revision: str
    wav: bytes


class ReviewOutcomeView(StrEnum):
    MATCH = "match"
    OMISSION = "omission"
    INCONCLUSIVE = "inconclusive"
    LYRIC_DIFFERENCES = "lyric_differences"


class EvidenceSourceView(StrEnum):
    FULL_MIX = "full_mix"
    ISOLATED_VOCAL = "isolated_vocal"


@dataclass(frozen=True)
class SavedTakeReviewSummaryView(View):
    review_id: str
    listener: str
    evidence_source: EvidenceSourceView
    outcome: ReviewOutcomeView
    created_at: str


@dataclass(frozen=True)
class SavedTakeReviewsView(View):
    reviews: tuple[SavedTakeReviewSummaryView, ...]


class TimingPrecisionView(StrEnum):
    PRECISE = "precise"
    APPROXIMATE = "approximate"
    INFERRED = "inferred"


@dataclass(frozen=True)
class AuditionWindowView(View):
    start_ms: int
    end_ms: int
    precision: TimingPrecisionView


@dataclass(frozen=True)
class ExpectedWordView(View):
    text: str
    source_word_index: int
    placement_index: int


@dataclass(frozen=True)
class ObservedWordView(View):
    text: str
    start_ms: int | None
    end_ms: int | None
    precision: TimingPrecisionView


@dataclass(frozen=True)
class FindingView(View):
    expected_words: tuple[ExpectedWordView, ...]
    audition_window: AuditionWindowView | None
    observed_words: tuple[ObservedWordView, ...] = ()
    unresolved: bool = False
    voices: tuple[str, ...] = ()


@dataclass(frozen=True)
class TakeReviewView(View):
    review_id: str
    take_id: str
    audio_revision: str
    arrangement_id: str
    arrangement_revision: str
    listener: str
    evidence_source: EvidenceSourceView
    observed_words: tuple[ObservedWordView, ...]
    outcome: ReviewOutcomeView
    findings: tuple[FindingView, ...]


@dataclass(frozen=True)
class ProducerRubricView(View):
    name: str
    revision: str
    criteria: str


@dataclass(frozen=True)
class RubricReviewView(View):
    review_id: str
    take_id: str
    audio_revision: str
    arrangement_id: str
    arrangement_revision: str
    rubric: ProducerRubricView
    eligible: bool
    score: int | None
    reason: str
    blind_review_id: str | None
    created_at: str


@dataclass(frozen=True)
class FinalistListView(View):
    rubric: ProducerRubricView
    finalists: tuple[RubricReviewView, ...]
    keeper: RubricReviewView | None


@dataclass(frozen=True)
class KeeperSelectionView(View):
    rubrics: tuple[ProducerRubricView, ...]
    saved: FinalistListView | None
