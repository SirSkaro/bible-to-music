"""Immutable results for callers of the application use cases."""

from dataclasses import dataclass
from enum import StrEnum

from bible_music.app.view_validation import View
from bible_music.app.views import DeletionImpactView


@dataclass(frozen=True)
class PassagePlanDeletionView(View):
    impact: DeletionImpactView
    confirmation: str


class WordEndingView(StrEnum):
    OTHER = "other"
    SEMICOLON = "semicolon"
    SENTENCE = "sentence"


class BoundaryConflictKindView(StrEnum):
    PIN = "pin"
    PROPOSED_CUT = "proposed_cut"
    SOURCE_END = "source_end"


class SourceEndpointAdviceView(StrEnum):
    SELECT_LAST_WORD = "select_last_word"
    REVISE_PARTIAL_REFERENCE = "revise_partial_reference"
    CHOOSE_ENDPOINT = "choose_endpoint"
    REVISE_PASSAGE = "revise_passage"


@dataclass(frozen=True)
class ScriptureRangeView(View):
    """An edition and its half-open range of word positions."""

    edition: str
    start: int
    stop: int
    reference: str
    text: str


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
class SourceEndpointView(View):
    choices: tuple[SongBoundaryView, ...] = ()
    selected: int | None = None
    partial_verse_requested: bool = False
    advice: SourceEndpointAdviceView | None = None

    @property
    def needs_selection(self) -> bool:
        return self.partial_verse_requested and self.selected is None


@dataclass(frozen=True)
class PassagePlanPreviewView(View):
    source: ScriptureRangeView
    pins: frozenset[int]
    legal_cuts: tuple[SongBoundaryView, ...]
    song_passages: tuple[ScriptureRangeView, ...]
    conflicts: tuple[BoundaryConflictView, ...]
    verses: tuple[VerseView, ...]
    source_endpoint: SourceEndpointView = SourceEndpointView()
    cuts: frozenset[int] = frozenset()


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
