"""Requests that change saved passage plans."""

from dataclasses import dataclass

from bible_music.domain.passage_plan import SongBoundaryPolicy


@dataclass(frozen=True)
class SavePassageCommand:
    edition_id: str
    reference: str
    policy: SongBoundaryPolicy
    pins: frozenset[int] = frozenset()
    cuts: frozenset[int] = frozenset()
