"""Quote an approved O2 request before sending it once."""

from collections.abc import Callable, Iterator
from contextlib import contextmanager
from decimal import Decimal
from email.utils import parsedate_to_datetime
from typing import Optional

from bible_music.app.generation.errors import (
    GenerationRejected,
    RecordingUnavailable,
    RecoveryFailed,
)
from bible_music.app.generation.ports.outbound import (
    RecoveryChecks,
    SubmissionAuthority,
)
from bible_music.app.generation.submission import QuotedJobSubmission
from bible_music.domain.generation_progress import GenerationProgress, GenerationReport
from bible_music.domain.generation_request import (
    GenerationRequest,
    GeneratorIdentity,
)
from bible_music.domain.production_run import (
    GenerationQuote,
    PriceBasis,
    RequestPrice,
)

from .https import TemporaryFailure
from .wavespeed import WAVESPEED_O2, estimate, song_inputs
from .wavespeed_http import WaveSpeedService, prediction_id


class WaveSpeedSubmission(QuotedJobSubmission):
    def __init__(
        self,
        service: WaveSpeedService,
        authority: SubmissionAuthority,
        checks: RecoveryChecks,
    ) -> None:
        super().__init__(authority)
        self._service = service
        self._checks = checks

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

    def _prepare_job(self, quote: GenerationQuote) -> Callable[[], str]:
        match quote.price.basis, song_inputs(quote.request, quote.work.choices):
            case PriceBasis.ESTIMATE, dict() as inputs:
                session = self._service.session()
                return lambda: session.submit(inputs)
        raise GenerationRejected("Expect an estimate for one WaveSpeed O2 performance.")

    def retrieve(self, progress: GenerationProgress, result_id: str) -> bytes:
        return WaveSpeedRecovery(self._service, self._checks).retrieve(
            progress, result_id
        )


def _retry_at(now: float, failures: int, header: Optional[str]) -> float:
    backoff = now + min(30, 2 ** min(failures, 5))
    if header is None:
        return backoff
    try:
        deadline = now + int(header)
    except (ValueError, OverflowError):
        try:
            deadline = parsedate_to_datetime(header).timestamp()
        except (ValueError, OverflowError, OSError):
            return backoff
    return max(backoff, deadline)


class WaveSpeedRecovery:
    def __init__(self, service: WaveSpeedService, checks: RecoveryChecks) -> None:
        self._service = service
        self._checks = checks
        self._original: tuple[GenerationProgress, str, int] | None = None

    def identity(self) -> GeneratorIdentity:
        return WAVESPEED_O2

    def reconcile(self, progress: GenerationProgress) -> GenerationReport:
        self._original = None
        if not progress.outstanding:
            return GenerationReport(None)
        key = progress.run_id, progress.operation.reservation.operation_id
        with self._observe(key, 0):
            job = prediction_id(progress.operation.evidence.job_id)
            session = self._service.session()
        now = self._service.now()
        failures = self._checks.claim_check(*key, now, now + 2)
        if failures is None:
            raise RecoveryFailed("Wait before checking again.")
        with self._observe(key, failures):
            prediction = session.prediction(job)
            try:
                updated = progress.advance(prediction.report)
            except ValueError as error:
                raise RecoveryFailed(
                    "WaveSpeed report conflicts with the saved result."
                ) from error
        if prediction.media is not None:
            self._original = (updated, prediction.media, failures)
        else:
            self._checks.schedule_check(
                *key, self._service.now() + 2, failures=0, automatic=True
            )
        return prediction.report

    @contextmanager
    def _observe(self, key: tuple[str, str], failures: int) -> Iterator[None]:
        try:
            yield
        except TemporaryFailure as error:
            deadline = _retry_at(self._service.now(), failures + 1, error.retry_after)
            self._checks.schedule_check(
                *key, deadline, failures=failures + 1, automatic=True
            )
            raise
        except RecoveryFailed:
            self._checks.schedule_check(
                *key, self._service.now(), failures=0, automatic=False
            )
            raise

    def retrieve(self, progress: GenerationProgress, result_id: str) -> bytes:
        if result_id not in progress.pending:
            raise RecoveryFailed("Only a pending WaveSpeed result can be retrieved.")
        if self._original is None:
            report = self.reconcile(progress)
            if report.delivery_loss is not None:
                raise RecordingUnavailable(report.delivery_loss)
        if self._original is None or self._original[0] != progress:
            raise RecoveryFailed("Resume the original WaveSpeed prediction.")
        _, url, failures = self._original
        self._original = None
        key = progress.run_id, progress.operation.reservation.operation_id
        with self._observe(key, failures):
            return self._service.download(url)
