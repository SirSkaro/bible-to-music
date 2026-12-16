"""Requests for read-only passage planning use cases."""

from dataclasses import dataclass

from bible_music.domain.passage_plan import SongBoundaryPolicy
from bible_music.domain.scripture import PassagePlanRevision


@dataclass(frozen=True)
class PreviewPassageQuery:
    translation: str
    reference: str
    text: str
    policy: SongBoundaryPolicy
    pins: frozenset[int] = frozenset()
    cuts: frozenset[int] = frozenset()
    source_stop: int | None = None


@dataclass(frozen=True)
class ProposeSongBoundariesQuery:
    translation: str
    reference: str
    text: str
    policy: SongBoundaryPolicy
    pins: frozenset[int] = frozenset()
    source_stop: int | None = None


@dataclass(frozen=True)
class ListPassagesQuery:
    """List saved source passages in the workspace."""


@dataclass(frozen=True)
class PreviewPassagePlanDeletionQuery:
    plan_revision: PassagePlanRevision
