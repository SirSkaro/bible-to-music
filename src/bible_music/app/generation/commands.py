from dataclasses import dataclass

from bible_music.domain.arrangement import ArrangementRevision
from bible_music.domain.scripture import SongPassage


@dataclass(frozen=True)
class GenerateTakesCommand:
    approval: ArrangementRevision
    song: SongPassage
    attempts_per_song: int
    operation_id: str
    budget_mills: int = 0
    confirmation: str | None = None


@dataclass(frozen=True)
class ResumeGenerationCommand:
    run_id: str
    operation_id: str
