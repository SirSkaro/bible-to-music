"""Recording availability and billing can become known in either order."""

from dataclasses import dataclass, replace
from typing import Self

from .generation_request import GenerationRequest
from .production_run import Evidence, Generation, PaidOperation, Status


@dataclass(frozen=True)
class GenerationReport:
    """An absent result list means the final set is still unknown."""

    evidence: Evidence | None
    result_ids: tuple[str, ...] | None = None


@dataclass(frozen=True)
class Recording:
    result_id: str
    take_id: str | None = None
    unavailable: str | None = None

    def __post_init__(self) -> None:
        if self.take_id and self.unavailable:
            raise ValueError("A saved recording is already available.")
        if not self.result_id.strip():
            raise ValueError("A recording needs a result identity.")


@dataclass(frozen=True)
class ProviderAccount:
    provider: str
    account_id: str

    def __post_init__(self) -> None:
        if not self.provider.strip() or not self.account_id.strip():
            raise ValueError("Identify the provider and account.")


@dataclass(frozen=True)
class GenerationProgress:
    run_id: str
    request: GenerationRequest
    operation: PaidOperation
    recordings: tuple[Recording, ...] | None = None
    account: ProviderAccount | None = None

    def bind_account(self, account: ProviderAccount) -> Self:
        if (
            self.account is not None
            or self.operation.evidence.status is not Status.RESERVED
        ):
            raise ValueError("Only a fresh reservation can bind an account.")
        return replace(self, account=account)

    def __post_init__(self) -> None:
        if self.account and self.account.provider != self.request.generator.provider:
            raise ValueError("The account belongs to a different provider.")
        work = self.operation.reservation.work
        if not isinstance(work, Generation):
            raise ValueError("Progress requires a generation operation.")
        if self.recordings is not None:
            if not self.operation.evidence.status.accepted:
                raise ValueError("Only accepted work can report recordings.")
            if len(self.recordings) > work.choices:
                raise ValueError("Results exceed the requested choices.")

    @property
    def pending(self) -> tuple[str, ...]:
        return tuple(
            r.result_id
            for r in self.recordings or ()
            if not r.take_id and not r.unavailable
        )

    @property
    def needs_report(self) -> bool:
        status = self.operation.evidence.status
        return not status.final or (status.accepted and self.recordings is None)

    @property
    def outstanding(self) -> bool:
        return self.needs_report or bool(self.pending)

    def advance(self, report: GenerationReport) -> Self:
        operation = self.operation
        if report.evidence is not None:
            operation = operation.record(report.evidence)
        recordings = self.recordings
        if report.result_ids is not None:
            if recordings is None:
                recordings = tuple(
                    Recording(identity) for identity in dict.fromkeys(report.result_ids)
                )
            elif {r.result_id for r in recordings} != set(report.result_ids):
                raise ValueError("Conflicting final result identities.")
        return replace(self, operation=operation, recordings=recordings)
