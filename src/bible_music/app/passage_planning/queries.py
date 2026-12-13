"""Requests for read-only passage planning use cases."""

from dataclasses import dataclass

from bible_music.domain.passage_plan import SongBoundaryPolicy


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
class ListPassagesQuery:
    """List saved source passages in the workspace."""
