from bible_music.domain.passage_plan import preview_source_passage
from bible_music.domain.scripture_parsing import ScriptureParsingStrategy

from ._scripture import _resolve_passage
from .errors import PassageNotFound as PassageNotFound
from .mapping.passage_preview import to_passage_plan_preview_view
from .ports.outbound import ScriptureLookup
from .queries import PreviewPassageQuery
from .views import PassagePlanPreviewView


class PreviewPassage:
    def __init__(
        self, scripture: ScriptureLookup, parser: ScriptureParsingStrategy
    ) -> None:
        self._scripture = scripture
        self._parser = parser

    def __call__(self, query: PreviewPassageQuery) -> PassagePlanPreviewView:
        """Preview a plan with cuts expressed as word positions in the supplied passage."""
        edition, source = _resolve_passage(
            self._scripture,
            self._parser,
            query.translation,
            query.reference,
            query.text,
            "preview",
        )
        return to_passage_plan_preview_view(
            preview_source_passage(
                edition, source, query.policy, query.pins, query.cuts
            ),
            edition.words,
        )
