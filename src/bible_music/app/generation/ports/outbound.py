from typing import Optional, Protocol

from bible_music.domain.arrangement import Arrangement
from bible_music.domain.generation_progress import (
    GenerationProgress,
    GenerationReport,
    ProviderAccount,
)
from bible_music.domain.generation_request import (
    GeneratedPerformance,
    GenerationRequest,
    GeneratorIdentity,
)
from bible_music.domain.production_run import (
    GenerationQuote,
    ProductionRun,
    RequestPrice,
    RunLimits,
)
from bible_music.domain.scripture import PassagePlanRevision, SongPassage
from bible_music.domain.take import Take


class GeneratorPreference(Protocol):
    def current(self) -> GeneratorIdentity: ...

    def label(self, generator: GeneratorIdentity) -> str: ...


class ApprovedArrangementReader(Protocol):
    def latest_arrangement(self, song: SongPassage) -> Optional[Arrangement]: ...


class GenerationRecords(Protocol):
    def mark_unavailable(
        self, run_id: str, operation_id: str, result_id: str, reason: str
    ) -> None: ...

    def record_progress(
        self, run_id: str, operation_id: str, report: GenerationReport
    ) -> GenerationProgress:
        """Commit evidence and final result identities before retrieval."""
        ...

    def progress(self, run_id: str, operation_id: str) -> GenerationProgress: ...


class RecordingRetrieval(Protocol):
    def identity(self) -> GeneratorIdentity: ...

    def retrieve(self, progress: GenerationProgress, result_id: str) -> bytes:
        """Fetch this original WAV without initiating new work."""
        ...


class GenerationRecovery(RecordingRetrieval, Protocol):
    def reconcile(self, progress: GenerationProgress) -> GenerationReport:
        """Poll the known job or check the original operation. Never submit."""
        ...


class GenerationAccounts(Protocol):
    def bind_account(
        self,
        run_id: str,
        operation_id: str,
        quote: GenerationQuote,
        account: ProviderAccount,
    ) -> None:
        """Commit the original account once before sending this admitted request."""
        ...


class GenerationLedger(GenerationRecords, Protocol):
    def admit(
        self,
        quote: GenerationQuote,
        limits: RunLimits,
        operation_id: str,
    ) -> ProductionRun:
        """Save the request and reserve against the current approval in one transaction."""
        ...


class VocalArtist(Protocol):
    def lead_vocal(self, approval: Arrangement) -> str: ...


class RequestPreparation(Protocol):
    def identity(self) -> GeneratorIdentity: ...

    def performance_count(self) -> int:
        """Number of full performances requested together by this configuration."""
        ...

    def prepare(self, approval: Arrangement) -> GenerationRequest:
        """Render the exact input or explain unsupported direction without submitting."""
        ...


class PerformanceGenerator(RequestPreparation, RecordingRetrieval, Protocol):
    def submit(
        self, run_id: str, operation_id: str, request: GenerationRequest
    ) -> tuple[GenerationReport, tuple[GeneratedPerformance, ...]]:
        """Submit once. Return the report and any recordings delivered inline."""
        ...


class QuotedSubmission(RecordingRetrieval, Protocol):
    def preview_price(
        self, request: GenerationRequest, performances: int
    ) -> Optional[RequestPrice]:
        """Price the entire request locally without credentials or communication."""
        ...

    def check_price(
        self, request: GenerationRequest, performances: int
    ) -> Optional[RequestPrice]:
        """After consent only, check the whole price without initiating paid work."""
        ...

    def submit_quoted(
        self, run_id: str, operation_id: str, quote: GenerationQuote
    ) -> tuple[GenerationReport, tuple[GeneratedPerformance, ...]]:
        """Submit only the admitted input and count under the inspected pricing terms."""
        ...


class TakeRegistration(Protocol):
    def register_generated_take(
        self,
        run_id: str,
        operation_id: str,
        take: Take,
        performance: GeneratedPerformance,
    ) -> str:
        """Save once and return the existing or newly registered take ID."""
        ...


class OfflineRunReader(Protocol):
    def generations(self, song: SongPassage) -> tuple[GenerationProgress, ...]: ...

    def offline_run(self, plan: PassagePlanRevision) -> Optional[ProductionRun]: ...
