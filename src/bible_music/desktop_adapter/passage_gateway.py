"""Translate planning requests and results at the desktop boundary."""

from collections.abc import Callable

from bible_music.app.passage_planning.commands import SavePassageCommand
from bible_music.app.passage_planning.errors import (
    BoundaryArtistUnavailable,
    InvalidPassagePlan,
    InvalidScripturePaste,
    InvalidSourceEndpoint,
    PassageNotFound,
    PassageStorageError,
)
from bible_music.app.passage_planning.ports.inbound import (
    PreviewPassagePort,
    ProposeSongBoundariesPort,
    SavePassagePort,
)
from bible_music.app.passage_planning.queries import (
    PreviewPassageQuery,
    ProposeSongBoundariesQuery,
)
from bible_music.app.passage_planning.views import (
    BoundaryConflictKindView,
    BoundaryConflictView,
    PassagePlanPreviewView,
    SavedPassageView,
    SongBoundaryView,
    SourceEndpointAdviceView,
)
from bible_music.domain.passage_plan import PermittedEnding, SongBoundaryPolicy

from .background import BackgroundGateway
from .passage_presenter import Boundary, PassageChoices, PassagePreview, Source

_ENDPOINT_ADVICE = {
    SourceEndpointAdviceView.SELECT_LAST_WORD: (
        "Choose the last word of the source passage in the final verse."
    ),
    SourceEndpointAdviceView.REVISE_PARTIAL_REFERENCE: (
        "The final verse has only one word. Use the whole verse or choose another range."
    ),
    SourceEndpointAdviceView.CHOOSE_ENDPOINT: "Choose a different source endpoint above.",
    SourceEndpointAdviceView.REVISE_PASSAGE: (
        "Revise the Scripture range, permitted endings, or pinned cuts."
    ),
}


class QtPassageGateway(BackgroundGateway):
    def __init__(
        self,
        preview: PreviewPassagePort,
        propose: ProposeSongBoundariesPort,
        save: SavePassagePort,
    ) -> None:
        super().__init__(
            (
                PassageNotFound,
                InvalidScripturePaste,
                InvalidSourceEndpoint,
                InvalidPassagePlan,
                BoundaryArtistUnavailable,
                PassageStorageError,
            ),
            "The passage operation failed. See the log for details.",
        )
        self._preview = preview
        self._propose = propose
        self._save = save

    def preview(
        self,
        choices: PassageChoices,
        show: Callable[[PassagePreview], None],
        failed: Callable[[str], None],
    ) -> None:
        source = choices.source
        query = PreviewPassageQuery(
            source.translation,
            source.reference,
            source.text,
            _policy(source),
            choices.pins,
            choices.cuts,
            choices.source_stop,
        )
        self._perform(lambda: _present(self._preview(query)), show, failed)

    def propose(
        self,
        choices: PassageChoices,
        show: Callable[[PassagePreview], None],
        failed: Callable[[str], None],
    ) -> None:
        source = choices.source
        query = ProposeSongBoundariesQuery(
            source.translation,
            source.reference,
            source.text,
            _policy(source),
            choices.pins,
            choices.source_stop,
        )
        self._perform(lambda: _present(self._propose(query)), show, failed)

    def save(
        self,
        choices: PassageChoices,
        saved: Callable[[SavedPassageView], None],
        failed: Callable[[str], None],
    ) -> None:
        source = choices.source
        command = SavePassageCommand(
            source.translation,
            source.reference,
            source.text,
            _policy(source),
            choices.pins,
            choices.cuts,
            choices.source_stop,
        )
        self._perform(lambda: self._save(command), saved, failed)


def _policy(source: Source) -> SongBoundaryPolicy:
    return SongBoundaryPolicy(
        PermittedEnding[source.ending.name], source.require_verse_end
    )


def _present(preview: PassagePlanPreviewView) -> PassagePreview:
    endpoint = preview.source_endpoint
    positions = {cut.position: _boundary_label(cut) for cut in preview.legal_cuts}
    for conflict in preview.conflicts:
        if conflict.kind in (
            BoundaryConflictKindView.PIN,
            BoundaryConflictKindView.PROPOSED_CUT,
        ):
            positions[conflict.position] = (
                f"Unavailable · {_conflict_location(conflict)}"
            )
    return PassagePreview(
        _description(preview),
        tuple(
            Boundary(position, label) for position, label in sorted(positions.items())
        ),
        preview.cuts,
        valid=bool(preview.song_passages),
        endpoints=tuple(
            Boundary(cut.position, _boundary_label(cut)) for cut in endpoint.choices
        ),
        needs_selection=endpoint.needs_selection,
        endpoint_prompt="Choose a last word"
        if endpoint.partial_verse_requested
        else "Use the whole pasted range",
    )


def _description(preview: PassagePlanPreviewView) -> str:
    endpoint = preview.source_endpoint
    advice = _ENDPOINT_ADVICE[endpoint.advice] if endpoint.advice is not None else ""
    if endpoint.needs_selection:
        lines = [advice]
    elif preview.conflicts:
        lines = [_conflict_text(conflict, advice) for conflict in preview.conflicts]
    else:
        lines = []
        for number, song in enumerate(preview.song_passages, start=1):
            if song.stop in preview.pins:
                ending = "Producer pinned"
            elif song.stop in preview.cuts:
                ending = "Artist proposed"
            else:
                ending = "Source endpoint"
            lines.extend(
                (f"Song {number} · {song.reference} · {ending}", song.text, "")
            )
    verse_count = len(preview.verses)
    verse_unit = "verse" if verse_count == 1 else "verses"
    lines.extend(("", f"{preview.source.reference} · {verse_count} {verse_unit}"))
    lines.extend(f"{verse.reference}  {verse.text}" for verse in preview.verses)
    return "\n".join(lines)


def _boundary_label(cut: SongBoundaryView) -> str:
    following = f" · before {cut.after.text} ({cut.after.verse})" if cut.after else ""
    return (
        f"After {cut.before.text} ({cut.before.verse}){following} · word {cut.position}"
    )


def _conflict_location(conflict: BoundaryConflictView) -> str:
    if conflict.boundary is None:
        return f"word {conflict.position}"
    return _boundary_label(conflict.boundary)


def _conflict_text(conflict: BoundaryConflictView, endpoint_guidance: str) -> str:
    location = _conflict_location(conflict)
    match conflict.kind:
        case BoundaryConflictKindView.SOURCE_END:
            return f"Source endpoint conflicts with the permitted endings. {location}. {endpoint_guidance}".rstrip()
        case BoundaryConflictKindView.PIN:
            message = f"Pinned cut conflicts with the permitted endings. {location}."
        case BoundaryConflictKindView.PROPOSED_CUT:
            message = f"Artist proposed an unavailable cut · {location}."
    guidance = (
        "Choose one of the available boundaries in the list."
        if conflict.legal_alternatives
        else "No legal alternatives under these rules."
    )
    return f"{message} {guidance}"
