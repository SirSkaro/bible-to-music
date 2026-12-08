"""Immutable results for callers of the application use cases."""

from dataclasses import dataclass
from enum import StrEnum

from bible_music.app.view_validation import View


@dataclass(frozen=True)
class TakeView(View):
    take_id: str
    audio_revision: str
    arrangement_id: str
    arrangement_revision: str


@dataclass(frozen=True)
class ExportWavView(View):
    take_id: str
    audio_revision: str
    destination: str


class ReviewOutcomeView(StrEnum):
    MATCH = "match"
    OMISSION = "omission"
    INCONCLUSIVE = "inconclusive"


class EvidenceSourceView(StrEnum):
    FULL_MIX = "full_mix"
    ISOLATED_VOCAL = "isolated_vocal"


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
class FindingView(View):
    omitted_word: str
    source_word_index: int
    placement_index: int
    audition_window: AuditionWindowView | None


@dataclass(frozen=True)
class ObservedWordView(View):
    text: str
    start_ms: int | None
    end_ms: int | None
    precision: TimingPrecisionView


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
