from typing import Optional, Protocol

from bible_music.domain.arrangement import Arrangement, ArrangementRevision
from bible_music.domain.production_run import (
    Evidence,
    Generation,
    ProductionRun,
    RunLimits,
)
from bible_music.domain.scripture import PassagePlanRevision
from bible_music.domain.take import Take


class GenerationLedger(Protocol):
    def admit(
        self,
        approval: ArrangementRevision,
        limits: RunLimits,
        operation_id: str,
        maximum_cents: int,
        work: Generation,
    ) -> tuple[ProductionRun, Arrangement]:
        """Reserve against the current approval and workspace in one transaction."""
        ...

    def record(
        self, run_id: str, operation_id: str, evidence: Evidence
    ) -> ProductionRun: ...


class PerformanceGenerator(Protocol):
    def generate(self, approval: Arrangement) -> bytes:
        """Return the original WAV of one full performance."""
        ...


class TakeRegistration(Protocol):
    def register_take(self, take: Take, wav: bytes) -> None: ...


class OfflineRunReader(Protocol):
    def offline_run(self, plan: PassagePlanRevision) -> Optional[ProductionRun]: ...
