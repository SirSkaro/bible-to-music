from typing import Protocol

from bible_music.domain.passage_plan import PassagePlan
from bible_music.domain.production_deletion import DeletionImpact
from bible_music.domain.scripture import (
    PassagePlanRevision,
    ScriptureRange,
    ScriptureWord,
    VerseReference,
)


class ScriptureLookup(Protocol):
    def resolve(self, reference: str) -> tuple[VerseReference, ...]:
        """Return the ordered verse references or raise KeyError for an unknown range."""
        ...


class SongBoundaryArtist(Protocol):
    def propose(
        self,
        words: tuple[ScriptureWord, ...],
        pins: frozenset[int],
        choices: frozenset[int],
    ) -> frozenset[int]:
        """Choose extra cuts in the selected words. Position n follows words[n - 1].

        Raise BoundaryArtistUnavailable on failure. An empty set keeps the pins alone.
        """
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


class PassagePlanDeletionPreview(Protocol):
    def preview_passage_plan_deletion(
        self, plan_revision: PassagePlanRevision
    ) -> DeletionImpact: ...


class PassagePlanDeletionWriter(Protocol):
    def delete_passage_plan(
        self, plan_revision: PassagePlanRevision, confirmation: str
    ) -> DeletionImpact:
        """Delete only if the plan is free of outstanding work and its impact still matches."""
        ...
