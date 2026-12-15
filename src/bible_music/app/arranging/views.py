from dataclasses import dataclass

from bible_music.app.view_validation import View


@dataclass(frozen=True)
class DirectionView(View):
    authority: str
    text: str


@dataclass(frozen=True)
class BriefView(View):
    structure: DirectionView
    genre: DirectionView
    prompt: DirectionView
    latitude: str
    refrain: str


@dataclass(frozen=True)
class PlacementView(View):
    section: str
    voice: str
    text: str
    origin: str
    start: int | None
    stop: int | None
    overlaps_with: int | None = None


@dataclass(frozen=True)
class ArrangementView(View):
    arrangement_id: str
    revision: str
    structure: str
    genre: str
    prompt: str
    placements: tuple[PlacementView, ...]
    brief: BriefView


@dataclass(frozen=True)
class LatestArrangementView(View):
    arrangement: ArrangementView | None
