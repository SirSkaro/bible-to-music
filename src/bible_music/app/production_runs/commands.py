from dataclasses import dataclass

from bible_music.domain.scripture import SongPassage
from bible_music.domain.take import AudioRevisionRef
from bible_music.domain.usd import USD


@dataclass(frozen=True)
class StartProductionRunCommand:
    budget: USD
    attempts_per_song: int
    repairs_per_take: int


@dataclass(frozen=True)
class ReserveGenerationCommand:
    run_id: str
    operation_id: str
    maximum: USD | None
    song: SongPassage
    choices: int


@dataclass(frozen=True)
class ConfirmAcceptanceCommand:
    run_id: str
    operation_id: str
    job_id: str | None


@dataclass(frozen=True)
class SettleOperationCommand:
    run_id: str
    operation_id: str
    charge: USD


@dataclass(frozen=True)
class ReportTimeoutCommand:
    run_id: str
    operation_id: str


@dataclass(frozen=True)
class ConfirmRejectionCommand:
    run_id: str
    operation_id: str


@dataclass(frozen=True)
class ReserveArtistCommand:
    run_id: str
    operation_id: str
    maximum: USD | None


@dataclass(frozen=True)
class ReserveListeningCommand:
    run_id: str
    operation_id: str
    maximum: USD | None
    audio: AudioRevisionRef


@dataclass(frozen=True)
class ReserveRegionRepairCommand:
    run_id: str
    operation_id: str
    maximum: USD | None
    parent: AudioRevisionRef
