from typing import Protocol

from bible_music.domain.passage_plan import PassagePlan
from bible_music.domain.scripture import ScriptureRange, VerseReference


class ScriptureLookup(Protocol):
    def resolve(self, reference: str) -> tuple[VerseReference, ...]:
        """Return the ordered verse references or raise KeyError for an unknown range."""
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
