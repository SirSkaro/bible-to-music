from bible_music.domain.passage_plan import PassagePlan

from ._scripture import _resolve_passage
from .commands import SavePassageCommand
from .mapping.saved_passage import to_saved_passage_view
from .ports.outbound import PassagePlanWriter, ScriptureLookup
from .views import SavedPassageView


class SavePassage:
    def __init__(self, scripture: ScriptureLookup, plans: PassagePlanWriter) -> None:
        self._scripture = scripture
        self._plans = plans

    def __call__(self, command: SavePassageCommand) -> SavedPassageView:
        reference = command.reference.strip()
        edition, source = _resolve_passage(
            self._scripture, command.edition_id, reference
        )
        plan = PassagePlan.create(
            edition, source, reference, command.policy, command.pins, command.cuts
        )
        self._plans.save(plan)
        return to_saved_passage_view(plan, frozenset())
