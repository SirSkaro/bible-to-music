"""Only an admitted submission can buy a song. A recovery reads one job."""

from bible_music.app.generation.errors import GenerationRejected, RecoveryFailed
from bible_music.app.generation.ports.outbound import GenerationAccounts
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


class FalSubmission(FalPricing):
    def __init__(self, service: FalService, accounts: GenerationAccounts) -> None:
        super().__init__(service.estimate)
        self._service = service
        self._accounts = accounts

    def submit_quoted(
        self, run_id: str, operation_id: str, quote: GenerationQuote
    ) -> tuple[GenerationReport, tuple[GeneratedPerformance, ...]]:
        inputs = song_inputs(quote.request, quote.work.choices)
        if inputs is None or quote.price.basis is not PriceBasis.ESTIMATE:
            raise GenerationRejected("Expect an estimate for one fal O2 performance.")
        try:
            session = self._service.session()
            account = session.account()
        except RecoveryFailed as error:
            raise GenerationRejected(str(error)) from error
        self._accounts.bind_account(run_id, operation_id, quote, account)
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
        if progress.account is None:
            raise RecoveryFailed("Cannot establish the original fal account.")
        job = request_id(progress.operation.evidence.job_id)
        session = self._service.session()
        if session.account() != progress.account:
            raise RecoveryFailed("Restore the original fal account.")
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
