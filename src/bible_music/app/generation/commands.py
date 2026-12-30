from dataclasses import dataclass

from bible_music.domain.arrangement import ArrangementRevision
from bible_music.domain.production_objective import BatchIntervention
from bible_music.domain.scripture import SongPassage
from bible_music.domain.usd import USD, ZERO_USD


@dataclass(frozen=True)
class GenerateTakesCommand:
    approval: ArrangementRevision
    song: SongPassage
    attempts_per_song: int
    operation_id: str
    budget: USD = ZERO_USD
    confirmation: str | None = None
    run_id: str | None = None
    automatic_review: bool = False


@dataclass(frozen=True)
class ResumeGenerationCommand:
    run_id: str
    operation_id: str


@dataclass(frozen=True)
class RecoverDueGenerationCommand:
    run_id: str
    operation_id: str


@dataclass(frozen=True)
class DelegateBatchCommand:
    song: SongPassage
    objective_id: str
    operation_id: str
    attempts_per_song: int
    budget: USD
    confirmation: str


@dataclass(frozen=True)
class CommissionNextRequestCommand:
    song: SongPassage
    objective_id: str
    operation_id: str


@dataclass(frozen=True)
class InterveneInBatchCommand:
    song: SongPassage
    objective_id: str
    action: BatchIntervention
