from typing import Optional, Protocol

from bible_music.domain.generation_request import GeneratorIdentity
from bible_music.domain.production_objective import ProductionObjective
from bible_music.domain.scripture import SongPassage


class ObjectiveWriter(Protocol):
    def save_objective(self, objective: ProductionObjective) -> None:
        """Append only if the named approval is still current for this song."""
        ...


class ObjectiveReader(Protocol):
    def latest_objective(self, song: SongPassage) -> Optional[ProductionObjective]: ...


class GeneratorPreference(Protocol):
    def current(self) -> GeneratorIdentity: ...
