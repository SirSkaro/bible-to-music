from typing import NamedTuple

from bible_music.domain.passage_plan import (
    BibleEdition,
    BoundaryConflictKind,
    PassagePlanPreview,
    SongBoundary,
    preview_source_passage,
)
from bible_music.domain.scripture import ScriptureRange
from bible_music.domain.scripture_parsing import ScriptureParsingStrategy

from ._scripture import _resolve_passage
from .errors import PassageNotFound as PassageNotFound
from .mapping.passage_preview import (
    to_passage_plan_preview_view,
    to_source_endpoint_view,
)
from .mapping.scripture import source_passage_reference
from .ports.outbound import ScriptureLookup, SongBoundaryArtist
from .queries import PreviewPassageQuery, ProposeSongBoundariesQuery
from .views import PassagePlanPreviewView, SourceEndpointAdviceView


class PreviewPassage:
    def __init__(
        self, scripture: ScriptureLookup, parser: ScriptureParsingStrategy
    ) -> None:
        self._scripture = scripture
        self._parser = parser

    def __call__(self, query: PreviewPassageQuery) -> PassagePlanPreviewView:
        """Preview a plan with cuts expressed as word positions in the supplied passage."""
        selection = _Selection.resolve(self._scripture, self._parser, query)
        return selection.view(selection.plan(query.cuts))


class ProposeSongBoundaries:
    def __init__(
        self,
        scripture: ScriptureLookup,
        parser: ScriptureParsingStrategy,
        artist: SongBoundaryArtist,
    ) -> None:
        self._scripture = scripture
        self._parser = parser
        self._artist = artist

    def __call__(self, query: ProposeSongBoundariesQuery) -> PassagePlanPreviewView:
        selection = _Selection.resolve(self._scripture, self._parser, query)
        pinned = selection.plan()
        choices = frozenset(cut.position for cut in pinned.legal_cuts).difference(
            query.pins
        )
        if pinned.conflicts or selection.needs_endpoint or not choices:
            return selection.view(pinned)
        cuts = self._artist.propose(
            selection.edition.words[: pinned.source.stop], query.pins, choices
        )
        return selection.view(selection.plan(cuts))


class _Selection(NamedTuple):
    edition: BibleEdition
    source: ScriptureRange
    partial_verse_ends: range | None
    query: PreviewPassageQuery | ProposeSongBoundariesQuery

    @classmethod
    def resolve(
        cls,
        scripture: ScriptureLookup,
        parser: ScriptureParsingStrategy,
        query: PreviewPassageQuery | ProposeSongBoundariesQuery,
    ) -> "_Selection":
        edition, source, partial_verse_ends = _resolve_passage(
            scripture,
            parser,
            query.translation,
            query.reference,
            query.text,
            "preview",
            query.source_stop,
        )
        return cls(edition, source, partial_verse_ends, query)

    @property
    def needs_endpoint(self) -> bool:
        return self.partial_verse_ends is not None and self.query.source_stop is None

    def plan(self, cuts: frozenset[int] = frozenset()) -> PassagePlanPreview:
        return preview_source_passage(
            self.edition, self.source, self.query.policy, self.query.pins, cuts
        )

    def view(self, preview: PassagePlanPreview) -> PassagePlanPreviewView:
        query = self.query
        choices, advice = _source_endpoint_options(
            self.edition,
            preview,
            query.source_stop,
            self.partial_verse_ends,
        )
        endpoint = to_source_endpoint_view(
            choices, query.source_stop, self.partial_verse_ends is not None, advice
        )
        return to_passage_plan_preview_view(
            preview,
            self.edition.words,
            source_reference=source_passage_reference(
                self.edition.words[: self.source.stop]
            )
            if query.source_stop is not None
            else None,
            source_endpoint=endpoint,
        )


def _source_endpoint_options(
    edition: BibleEdition,
    preview: PassagePlanPreview,
    selected: int | None,
    partial_verse_ends: range | None,
) -> tuple[tuple[SongBoundary, ...], SourceEndpointAdviceView | None]:
    if partial_verse_ends is not None and selected is None:
        choices = _partial_endpoints(edition, partial_verse_ends)
        advice = (
            SourceEndpointAdviceView.SELECT_LAST_WORD
            if choices
            else SourceEndpointAdviceView.REVISE_PARTIAL_REFERENCE
        )
        return choices, advice

    conflict = next(
        (
            item
            for item in preview.conflicts
            if item.kind is BoundaryConflictKind.SOURCE_END
        ),
        None,
    )
    current = edition.boundary_at(selected) if selected is not None else None
    choices = (current,) if current is not None else ()
    if conflict is None:
        if partial_verse_ends is not None:
            choices = _partial_endpoints(edition, partial_verse_ends)
        return choices, None
    last_cut = max(preview.pins | preview.cuts, default=preview.source.start)
    alternatives = tuple(
        cut
        for cut in conflict.legal_alternatives
        if cut.position > last_cut
        and (partial_verse_ends is None or cut.position in partial_verse_ends)
    )
    advice = (
        SourceEndpointAdviceView.CHOOSE_ENDPOINT
        if alternatives
        else SourceEndpointAdviceView.REVISE_PASSAGE
    )
    return (*choices, *alternatives), advice


def _partial_endpoints(
    edition: BibleEdition, positions: range
) -> tuple[SongBoundary, ...]:
    return tuple(
        choice
        for position in positions
        if (choice := edition.boundary_at(position)) is not None
    )
