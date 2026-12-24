"""Quote an approved O2 request before sending it once."""

from decimal import Decimal
from typing import Optional

from bible_music.app.generation.errors import GenerationRejected, RecoveryFailed
from bible_music.app.generation.ports.outbound import SubmissionAuthority
from bible_music.domain.generation_progress import GenerationProgress, GenerationReport
from bible_music.domain.generation_request import (
    GeneratedPerformance,
    GenerationRequest,
    GeneratorIdentity,
)
from bible_music.domain.production_run import (
    Evidence,
    GenerationQuote,
    PriceBasis,
    RequestPrice,
    Status,
)

from .wavespeed import WAVESPEED_O2, estimate, song_inputs
from .wavespeed_http import WaveSpeedService, prediction_id


class WaveSpeedSubmission:
    def __init__(
        self, service: WaveSpeedService, authority: SubmissionAuthority
    ) -> None:
        self._service = service
        self._authority = authority

    def identity(self) -> GeneratorIdentity:
        return WAVESPEED_O2

    def preview_price(
        self, request: GenerationRequest, performances: int
    ) -> Optional[RequestPrice]:
        if song_inputs(request, performances) is None:
            return None
        return estimate(Decimal("0.07"), self._service.reads_usd)

    def check_price(
        self, request: GenerationRequest, performances: int
    ) -> Optional[RequestPrice]:
        inputs = song_inputs(request, performances)
        if inputs is None:
            return None
        try:
            total = self._service.session().price(inputs)
        except RecoveryFailed:
            return None
        return estimate(total, self._service.reads_usd)

    def submit_quoted(
        self, run_id: str, operation_id: str, quote: GenerationQuote
    ) -> tuple[GenerationReport, tuple[GeneratedPerformance, ...]]:
        match quote.price.basis, song_inputs(quote.request, quote.work.choices):
            case PriceBasis.ESTIMATE, dict() as inputs:
                pass
            case _:
                raise GenerationRejected(
                    "Expect an estimate for one WaveSpeed O2 performance."
                )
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
        return WaveSpeedRecovery(self._service).retrieve(progress, result_id)


class WaveSpeedRecovery:
    def __init__(self, service: WaveSpeedService) -> None:
        self._service = service
        self._original: tuple[GenerationProgress, str] | None = None

    def identity(self) -> GeneratorIdentity:
        return WAVESPEED_O2

    def reconcile(self, progress: GenerationProgress) -> GenerationReport:
        self._original = None
        if not progress.outstanding:
            return GenerationReport(None)
        job = prediction_id(progress.operation.evidence.job_id)
        prediction = self._service.session().prediction(job)
        try:
            updated = progress.advance(prediction.report)
        except ValueError as error:
            raise RecoveryFailed(
                "WaveSpeed report conflicts with the saved result."
            ) from error
        if prediction.media is not None:
            self._original = (updated, prediction.media)
        return prediction.report

    def retrieve(self, progress: GenerationProgress, result_id: str) -> bytes:
        if result_id not in progress.pending:
            raise RecoveryFailed("Only a pending WaveSpeed result can be retrieved.")
        if self._original is None:
            self.reconcile(progress)
        if self._original is None or self._original[0] != progress:
            raise RecoveryFailed("Resume the original WaveSpeed prediction.")
        _, url = self._original
        self._original = None
        return self._service.download(url)
