from dataclasses import dataclass

from bible_music.domain.scripture import SongPassage


@dataclass(frozen=True)
class InspectProductionObjectiveQuery:
    song: SongPassage
