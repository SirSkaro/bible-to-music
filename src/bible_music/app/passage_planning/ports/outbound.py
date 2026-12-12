from typing import Protocol

from bible_music.domain.passage_plan import BibleEdition, PassagePlan
from bible_music.domain.scripture import ScriptureRange


class ScriptureLookup(Protocol):
    def resolve(
        self, edition_id: str, reference: str
    ) -> tuple[BibleEdition, ScriptureRange]:
        """Resolve a passage or raise KeyError for an unknown edition or reference."""
        ...


class PassagePlanWriter(Protocol):
    def save(self, plan: PassagePlan) -> None:
        """Persist an approved passage plan."""
        ...


class PassagePlanCatalog(Protocol):
    def list_passages(
        self,
    ) -> tuple[tuple[PassagePlan, frozenset[ScriptureRange]], ...]:
        """Return saved plans and their song passages with keepers in activity order."""
        ...
