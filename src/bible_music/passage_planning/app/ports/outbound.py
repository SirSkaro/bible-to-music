from typing import Protocol

from bible_music.domain.passage_plan import BibleEdition
from bible_music.domain.scripture import ScriptureRange


class ScriptureLookup(Protocol):
    def resolve(
        self, edition_id: str, reference: str
    ) -> tuple[BibleEdition, ScriptureRange]:
        """Resolve a passage or raise KeyError for an unknown edition or reference."""
        ...
