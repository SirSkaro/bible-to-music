from dataclasses import dataclass

from bible_music.domain.arrangement import ArrangementRevision
from bible_music.domain.scripture import SongPassage


@dataclass(frozen=True)
class GenerationHistoryQuery:
    song: SongPassage


@dataclass(frozen=True)
class GenerationOfferQuery:
    song: SongPassage
    approval: ArrangementRevision
    run_id: str | None = None


@dataclass(frozen=True)
class InspectGenerationQuery:
    song: SongPassage
    approval: ArrangementRevision
