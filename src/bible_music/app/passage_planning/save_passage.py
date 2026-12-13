from uuid import uuid4

from bible_music.domain.passage_plan import PassagePlan
from bible_music.domain.scripture_parsing import ScriptureParsingStrategy

from ._scripture import _resolve_passage
from .commands import SavePassageCommand
from .errors import InvalidSourceEndpoint
from .mapping.saved_passage import to_saved_passage_view
from .mapping.scripture import source_passage_reference
from .ports.outbound import PassagePlanWriter, ScriptureLookup
from .views import SavedPassageView


class SavePassage:
    def __init__(
        self,
        scripture: ScriptureLookup,
        parser: ScriptureParsingStrategy,
        plans: PassagePlanWriter,
    ) -> None:
        self._scripture = scripture
        self._parser = parser
        self._plans = plans

    def __call__(self, command: SavePassageCommand) -> SavedPassageView:
        reference = command.reference.strip()
        edition, source, partial_verse_ends = _resolve_passage(
            self._scripture,
            self._parser,
            command.translation,
            reference,
            command.text,
            uuid4().hex,
            command.source_stop,
        )
        if partial_verse_ends is not None and command.source_stop is None:
            raise InvalidSourceEndpoint("Choose the last word of the source passage.")
        if command.source_stop is not None:
            reference = source_passage_reference(edition.words[: source.stop])
        plan = PassagePlan.create(
            edition,
            source,
            reference,
            command.policy,
            command.pins,
            command.cuts,
            translation=command.translation,
            pasted_text=command.text,
        )
        self._plans.save(plan)
        return to_saved_passage_view(plan, frozenset())
