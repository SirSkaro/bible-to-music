from dataclasses import dataclass

from bible_music.domain.creative_direction import ProducerBrief
from bible_music.domain.scripture import SongPassage


@dataclass(frozen=True)
class PreviewArrangementCommand:
    song: SongPassage
    brief: ProducerBrief


@dataclass(frozen=True)
class ApproveArrangementCommand:
    song: SongPassage
    arrangement_id: str
