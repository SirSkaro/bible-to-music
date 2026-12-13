"""Immutable results for callers of the application use cases."""

from dataclasses import dataclass
from enum import StrEnum

from bible_music.app.view_validation import View


class WordEndingView(StrEnum):
    OTHER = "other"
    SEMICOLON = "semicolon"
    SENTENCE = "sentence"


class BoundaryConflictKindView(StrEnum):
    PIN = "pin"
    PROPOSED_CUT = "proposed_cut"
    SOURCE_END = "source_end"


@dataclass(frozen=True)
class ScriptureRangeView(View):
    """An edition and its half-open range of word positions."""

    edition: str
    start: int
    stop: int
    reference: str


@dataclass(frozen=True)
class VerseView(View):
    reference: str
    text: str


@dataclass(frozen=True)
class ScriptureWordView(View):
    text: str
    verse: str
    ending: WordEndingView
    verse_end: bool


@dataclass(frozen=True)
class SongBoundaryView(View):
    position: int
    before: ScriptureWordView
    after: ScriptureWordView | None


@dataclass(frozen=True)
class BoundaryConflictView(View):
    kind: BoundaryConflictKindView
    position: int
    boundary: SongBoundaryView | None
    legal_alternatives: tuple[SongBoundaryView, ...]


@dataclass(frozen=True)
class PassagePlanPreviewView(View):
    source: ScriptureRangeView
    pins: frozenset[int]
    legal_cuts: tuple[SongBoundaryView, ...]
    song_passages: tuple[ScriptureRangeView, ...]
    conflicts: tuple[BoundaryConflictView, ...]
    verses: tuple[VerseView, ...]


@dataclass(frozen=True)
class SavedSongPassageView(View):
    start: int
    stop: int
    has_keeper: bool
    reference: str
    text: str


@dataclass(frozen=True)
class SavedPassageView(View):
    plan_id: str
    revision: str
    edition_id: str
    reference: str
    translation: str
    start: int
    stop: int
    song_passages: tuple[SavedSongPassageView, ...]


@dataclass(frozen=True)
class ListPassagesView(View):
    passages: tuple[SavedPassageView, ...]
