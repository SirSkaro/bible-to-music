from typing import Optional, Protocol

from bible_music.domain.arrangement import Arrangement
from bible_music.domain.generation_request import GenerationRequest
from bible_music.domain.production_run import (
    Evidence,
    Generation,
    ProductionRun,
    RunLimits,
)
from bible_music.domain.scripture import PassagePlanRevision, SongPassage
from bible_music.domain.take import Take


class ApprovedArrangementReader(Protocol):
    def latest_arrangement(self, song: SongPassage) -> Optional[Arrangement]: ...


class GenerationLedger(Protocol):
    def admit(
        self,
        request: GenerationRequest,
        limits: RunLimits,
        operation_id: str,
        maximum_cents: int,
        work: Generation,
    ) -> ProductionRun:
        """Save the request and reserve against the current approval in one transaction."""
        ...

    def record(
        self, run_id: str, operation_id: str, evidence: Evidence
    ) -> ProductionRun: ...


class PerformanceGenerator(Protocol):
    def prepare(self, approval: Arrangement) -> GenerationRequest:
        """Render the exact input or explain unsupported direction without submitting."""
        ...

    def generate(self, request: GenerationRequest) -> bytes:
        """Return the original WAV of one full performance."""
        ...


class TakeRegistration(Protocol):
    def register_generated_take(
        self, run_id: str, operation_id: str, take: Take, wav: bytes
    ) -> None: ...


class OfflineRunReader(Protocol):
    def offline_run(self, plan: PassagePlanRevision) -> Optional[ProductionRun]: ...
