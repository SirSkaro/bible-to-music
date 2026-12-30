from typing import Optional, Protocol

from bible_music.domain.arrangement import Arrangement
from bible_music.domain.generation_progress import GenerationProgress, GenerationReport
from bible_music.domain.generation_request import (
    GeneratedPerformance,
    GenerationRequest,
    GeneratorIdentity,
)
from bible_music.domain.production_objective import BatchAuthority, BatchIntervention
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


class RecoveryChecks(Protocol):
    def claim_check(
        self, run_id: str, operation_id: str, now: float, next_check: float
    ) -> Optional[int]:
        """Reserve the interval in Unix seconds. Return prior failures or None if early."""
        ...

    def schedule_check(
        self,
        run_id: str,
        operation_id: str,
        after: float,
        *,
        failures: int,
        automatic: bool,
    ) -> None:
        """Extend the deadline or pause automatic checks until manual intervention."""
        ...


class RecoveryTimingReader(Protocol):
    def next_automatic_check(self, run_id: str, operation_id: str) -> Optional[float]:
        """For outstanding work only. None requires attention, zero allows immediate checking."""
        ...


class GenerationRecords(Protocol):
    def pause_automatic_checks(self, run_id: str, operation_id: str) -> None: ...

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


class SubmissionAuthority(Protocol):
    def begin_submission(
        self, run_id: str, operation_id: str, quote: GenerationQuote
    ) -> None:
        """Commit uncertainty once for the exact admitted quote before sending."""
        ...


class PlanRunReader(Protocol):
    def run_for_plan(
        self, plan: PassagePlanRevision, *, run_id: Optional[str] = None
    ) -> Optional[ProductionRun]:
        """Inspect the plan's run or the named planning budget without linking it."""
        ...


class SubmissionRecords(GenerationRecords, Protocol):
    def reject_unsubmitted(
        self, run_id: str, operation_id: str, quote: GenerationQuote
    ) -> None:
        """Release a local refusal only while the exact reservation is still fresh."""
        ...


class BatchReader(Protocol):
    def batch_snapshot(
        self, song: SongPassage, objective_id: str
    ) -> tuple[BatchAuthority, Optional[ProductionRun]]:
        """Read the named current objective, linked operations and run together."""
        ...


class BatchControl(Protocol):
    def intervene(
        self, song: SongPassage, objective_id: str, action: BatchIntervention
    ) -> BatchAuthority:
        """Apply the instruction to the current delegation atomically with admission checks."""
        ...


class BatchLedger(BatchReader, SubmissionRecords, Protocol):
    def admit_delegated(
        self,
        quote: GenerationQuote,
        limits: RunLimits,
        operation_id: str,
        *,
        objective_id: str,
        delegation: Optional[GenerationQuote] = None,
    ) -> ProductionRun:
        """Start the delegation on first admission or require the saved authority."""
        ...


class GenerationLedger(SubmissionRecords, PlanRunReader, Protocol):
    def admit(
        self,
        quote: GenerationQuote,
        limits: RunLimits,
        operation_id: str,
        *,
        run_id: Optional[str] = None,
        automatic_review: bool,
    ) -> ProductionRun:
        """Link the plan, reserve and save the approved request in one transaction.

        Save the instruction for local blind review of each original here.
        Honor a named run. Only a new run takes its repair limit from these defaults.
        """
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
        """Consume permission for the exact admission before sending once.

        Raise GenerationRejected for a local refusal. Return provider evidence,
        including any confirmed rejection after submission, in the report.
        """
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


class GenerationHistoryReader(Protocol):
    def generations(self, song: SongPassage) -> tuple[GenerationProgress, ...]: ...


class GenerationSnapshotReader(Protocol):
    def generation_snapshot(
        self, song: SongPassage
    ) -> tuple[Optional[ProductionRun], tuple[GenerationProgress, ...]]:
        """Read the plan's run and this song's operations at the same instant."""
        ...


class RecoveryScheduleReader(RecoveryTimingReader, Protocol):
    def outstanding_generations(self) -> tuple[GenerationProgress, ...]: ...
