from dataclasses import dataclass

from bible_music.domain.arrangement import ArrangementRevision
from bible_music.domain.generation_request import GeneratorIdentity
from bible_music.domain.scripture import SongPassage


@dataclass(frozen=True)
class SaveProductionObjectiveCommand:
    song: SongPassage
    approval: ArrangementRevision
    generator: GeneratorIdentity
    performances: int
    automatic_review: bool
