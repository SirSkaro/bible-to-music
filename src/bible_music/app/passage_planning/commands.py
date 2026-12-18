"""Requests that change saved passage plans."""

from dataclasses import dataclass

from bible_music.domain.passage_plan import SongBoundaryPolicy
from bible_music.domain.scripture import PassagePlanRevision


@dataclass(frozen=True)
class SavePassageCommand:
    translation: str
    reference: str
    text: str
    policy: SongBoundaryPolicy
    pins: frozenset[int] = frozenset()
    cuts: frozenset[int] = frozenset()
    source_stop: int | None = None


@dataclass(frozen=True)
class DeletePassagePlanCommand:
    plan_revision: PassagePlanRevision
    confirmation: str
