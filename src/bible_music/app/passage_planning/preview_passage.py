from bible_music.domain.passage_plan import (
    BibleEdition,
    BoundaryConflictKind,
    PassagePlanPreview,
    SongBoundary,
    preview_source_passage,
)
from bible_music.domain.scripture_parsing import ScriptureParsingStrategy

from ._scripture import _resolve_passage
from .errors import PassageNotFound as PassageNotFound
from .mapping.passage_preview import (
    to_passage_plan_preview_view,
    to_source_endpoint_view,
)
from .mapping.scripture import source_passage_reference
from .ports.outbound import ScriptureLookup
from .queries import PreviewPassageQuery
from .views import PassagePlanPreviewView, SourceEndpointAdviceView


class PreviewPassage:
    def __init__(
        self, scripture: ScriptureLookup, parser: ScriptureParsingStrategy
    ) -> None:
        self._scripture = scripture
        self._parser = parser

    def __call__(self, query: PreviewPassageQuery) -> PassagePlanPreviewView:
        """Preview a plan with cuts expressed as word positions in the supplied passage."""
        edition, source, partial_verse_ends = _resolve_passage(
            self._scripture,
            self._parser,
            query.translation,
            query.reference,
            query.text,
            "preview",
            query.source_stop,
        )
        preview = preview_source_passage(
            edition, source, query.policy, query.pins, query.cuts
        )
        choices, advice = _source_endpoint_options(
            edition,
            preview,
            query.source_stop,
            partial_verse_ends,
            query.pins | query.cuts,
        )
        endpoint = to_source_endpoint_view(
            choices, query.source_stop, partial_verse_ends is not None, advice
        )
        return to_passage_plan_preview_view(
            preview,
            edition.words,
            source_reference=source_passage_reference(edition.words[: source.stop])
            if query.source_stop is not None
            else None,
            source_endpoint=endpoint,
        )


def _source_endpoint_options(
    edition: BibleEdition,
    preview: PassagePlanPreview,
    selected: int | None,
    partial_verse_ends: range | None,
    cuts: frozenset[int],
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
    last_cut = max(cuts, default=preview.source.start)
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
