"""Immutable results shared across application capabilities."""

from dataclasses import dataclass

from .view_validation import View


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
    objective_ids: tuple[str, ...] = ()


@dataclass(frozen=True)
class SongPassageView(View):
    plan_id: str
    plan_revision: str
    edition: str
    source_start: int
    source_stop: int
