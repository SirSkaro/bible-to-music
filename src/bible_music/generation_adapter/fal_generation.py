"""Only an admitted submission can buy a song. A recovery reads one job."""

from bible_music.app.generation.errors import GenerationRejected, RecoveryFailed
from bible_music.app.generation.ports.outbound import SubmissionAuthority
from bible_music.domain.generation_progress import GenerationProgress, GenerationReport
from bible_music.domain.generation_request import (
    GeneratedPerformance,
    GeneratorIdentity,
)
from bible_music.domain.production_run import (
    Evidence,
    GenerationQuote,
    PriceBasis,
    Status,
)

from .fal import FAL_O2, FalPricing, song_inputs
from .fal_http import FalService, Session, request_id
from .fal_recording import Original


def _submission_inputs(quote: GenerationQuote) -> dict[str, str]:
    match quote.price.basis, song_inputs(quote.request, quote.work.choices):
        case PriceBasis.ESTIMATE, dict() as inputs:
            return inputs
    raise GenerationRejected("Expect an estimate for one fal O2 performance.")


class FalSubmission(FalPricing):
    def __init__(self, service: FalService, authority: SubmissionAuthority) -> None:
        super().__init__(service.estimate, service.reads_usd)
        self._service = service
        self._authority = authority

    def submit_quoted(
        self, run_id: str, operation_id: str, quote: GenerationQuote
    ) -> tuple[GenerationReport, tuple[GeneratedPerformance, ...]]:
        inputs = _submission_inputs(quote)
        try:
            session = self._service.session()
        except RecoveryFailed as error:
            raise GenerationRejected(str(error)) from error
        self._authority.begin_submission(run_id, operation_id, quote)
        try:
            evidence = Evidence(Status.ACCEPTED, session.submit(inputs))
        except RecoveryFailed:
            evidence = Evidence(Status.UNCERTAIN)
        return GenerationReport(evidence), ()

    def retrieve(self, progress: GenerationProgress, result_id: str) -> bytes:
        return FalRecovery(self._service).retrieve(progress, result_id)


class FalRecovery:
    def __init__(self, service: FalService) -> None:
        self._service = service
        self._original: tuple[GenerationProgress, Session, Original] | None = None

    def identity(self) -> GeneratorIdentity:
        return FAL_O2

    def reconcile(self, progress: GenerationProgress) -> GenerationReport:
        self._original = None
        if not progress.outstanding:
            return GenerationReport(None)
        job = request_id(progress.operation.evidence.job_id)
        session = self._service.session()
        if not session.completed(job):
            return GenerationReport(None)
        result = session.result(job)
        original = Original.from_result(job, result) if result is not None else None
        report = GenerationReport(None, (original.result_id,) if original else ())
        try:
            updated = progress.advance(report)
        except ValueError as error:
            raise RecoveryFailed(
                "A different fal result conflicts with the original."
            ) from error
        if original:
            self._original = (updated, session, original)
        return report

    def retrieve(self, progress: GenerationProgress, result_id: str) -> bytes:
        if result_id not in progress.pending:
            raise RecoveryFailed("Only a pending fal result can be retrieved.")
        if self._original is None:
            self.reconcile(progress)
        if self._original is None or self._original[0] != progress:
            raise RecoveryFailed("Resume the original fal operation.")
        _, session, original = self._original
        self._original = None
        return session.download(original)
