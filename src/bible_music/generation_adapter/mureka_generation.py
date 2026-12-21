"""Submit an admitted O2 performance once. Resume has no submission capability."""

from typing import Optional, cast
from urllib.parse import quote as path_segment

from bible_music.app.generation.errors import GenerationRejected, RecoveryFailed
from bible_music.app.generation.ports.outbound import GenerationAccounts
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
    Evidence,
    Generation,
    GenerationQuote,
    RequestPrice,
    Status,
)

from .mureka import O2
from .mureka_http import MurekaService, Session, Supply, authenticate, download


def _results(task: dict[str, object], expected: int) -> dict[str, object]:
    choices = task.get("choices")
    if not isinstance(choices, list):
        raise RecoveryFailed("Mureka has not confirmed the final recordings.")
    links: dict[str, object] = {}
    for choice in choices:
        if not isinstance(choice, dict):
            raise RecoveryFailed("Invalid Mureka choice.")
        result = choice.get("id")
        if not isinstance(result, str) or not result.strip():
            raise RecoveryFailed("Missing Mureka song identity.")
        links[result] = choice.get("wav_url")
    if len(links) != expected:
        raise RecoveryFailed(
            "Mureka has not confirmed the requested number of recordings."
        )
    return links


def _poll(
    session: Session, job: str, progress: GenerationProgress
) -> Optional[dict[str, object]]:
    task = session.request("/v1/song/query/" + path_segment(job, safe=""))
    if task.get("id") != job:
        raise RecoveryFailed("Mureka returned a different task.")
    state = task.get("status")
    if state in ("preparing", "queued", "running", "streaming"):
        return None
    if state != "succeeded":
        reason = state if state in ("failed", "cancelled", "timeouted") else "unknown"
        raise RecoveryFailed(f"Mureka task {reason}. Results remain unresolved.")
    work = cast(Generation, progress.operation.reservation.work)
    links = _results(task, work.choices)
    if progress.recordings is not None and links.keys() != {
        r.result_id for r in progress.recordings
    }:
        raise RecoveryFailed("Mureka returned a different set of recordings.")
    return links


def _settlement(
    service: MurekaService, account: ProviderAccount, job: str, previous: Evidence
) -> Optional[Evidence]:
    if previous.status.final:
        return None
    try:
        charge = service.confirmed_charge(account, job)
    except RecoveryFailed:
        # The original recordings can still be available while billing is offline.
        return None
    if charge is None:
        return None
    return Evidence(Status.SETTLED, job, charge)


def _origin(progress: GenerationProgress) -> tuple[object, ...]:
    operation = progress.operation
    return (
        progress.run_id,
        operation.reservation.operation_id,
        progress.account,
        operation.evidence.job_id,
    )


class MurekaRecovery:
    """One Resume invocation shares one task check across its missing originals."""

    def __init__(self, service: MurekaService, supply: Supply) -> None:
        self._service = service
        self._supply = supply
        self._links: dict[str, object] = {}
        self._origin: tuple[object, ...] = ()

    def identity(self) -> GeneratorIdentity:
        return O2

    def reconcile(self, progress: GenerationProgress) -> GenerationReport:
        if not progress.outstanding:
            return GenerationReport(None)
        self._origin = _origin(progress)
        self._links = {}
        job = progress.operation.evidence.job_id
        if job is None:
            raise RecoveryFailed(
                "No Mureka task ID. Keep the reservation and do not resubmit."
            )
        if progress.account is None:
            raise RecoveryFailed("Cannot establish the original Mureka account.")
        session, account = authenticate(self._service, self._supply)
        if progress.account != account:
            raise RecoveryFailed("Restore the original Mureka account to resume.")
        evidence = None
        if progress.needs_report:
            evidence = _settlement(
                self._service, account, job, progress.operation.evidence
            )
        try:
            links = _poll(session, job, progress)
        except RecoveryFailed:
            if evidence is None:
                raise
            # A failed task read cannot undo a separately confirmed debit.
            return GenerationReport(evidence)
        if links is None:
            return GenerationReport(evidence)
        self._links = links
        return GenerationReport(evidence, tuple(links))

    def retrieve(self, progress: GenerationProgress, result_id: str) -> bytes:
        if result_id not in progress.pending:
            raise RecoveryFailed("Only a pending result can be retrieved.")
        if not self._origin:
            self.reconcile(progress)
        if self._origin != _origin(progress):
            raise RecoveryFailed("Resume the original Mureka operation.")
        return download(self._service, self._links.get(result_id))


class MurekaSubmission:
    def __init__(
        self, service: MurekaService, supply: Supply, accounts: GenerationAccounts
    ) -> None:
        self._service = service
        self._supply = supply
        self._accounts = accounts

    def identity(self) -> GeneratorIdentity:
        return O2

    def preview_price(
        self, request: GenerationRequest, performances: int
    ) -> Optional[RequestPrice]:
        maximum = self._service.maximum(request, performances)
        return RequestPrice(maximum) if maximum is not None else None

    # The scripted direct service supplies a local bound even at authorization.
    check_price = preview_price

    def submit_quoted(
        self, run_id: str, operation_id: str, quote: GenerationQuote
    ) -> tuple[GenerationReport, tuple[GeneratedPerformance, ...]]:
        request = quote.request
        request.require_generator(O2)
        if self.check_price(request, quote.work.choices) != quote.price:
            raise GenerationRejected("Mureka price changed. Inspect the new offer.")
        try:
            session, account = authenticate(self._service, self._supply)
        except RecoveryFailed as error:
            raise GenerationRejected(str(error)) from error
        self._accounts.bind_account(run_id, operation_id, quote, account)
        body = {
            "model": request.generator.model,
            "lyrics": request.lyrics,
            "prompt": request.prompt,
            "gender": request.lead_vocal,
            "n": quote.work.choices,
            "stream": False,
        }
        try:
            task = session.request("/v1/song/generate", body)
            job = task.get("id")
            if isinstance(job, str) and job.strip():
                return GenerationReport(Evidence(Status.ACCEPTED, job)), ()
        except RecoveryFailed:
            pass
        return GenerationReport(Evidence(Status.UNCERTAIN)), ()

    def retrieve(self, progress: GenerationProgress, result_id: str) -> bytes:
        return MurekaRecovery(self._service, self._supply).retrieve(progress, result_id)
