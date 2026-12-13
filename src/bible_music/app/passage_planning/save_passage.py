from uuid import uuid4

from bible_music.domain.passage_plan import PassagePlan
from bible_music.domain.scripture_parsing import ScriptureParsingStrategy

from ._scripture import _resolve_passage
from .commands import SavePassageCommand
from .mapping.saved_passage import to_saved_passage_view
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
        edition, source = _resolve_passage(
            self._scripture,
            self._parser,
            command.translation,
            reference,
            command.text,
            uuid4().hex,
        )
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
