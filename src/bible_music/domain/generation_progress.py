"""Recording availability and billing can become known in either order."""

from dataclasses import dataclass, replace
from typing import Self

from .generation_request import GenerationRequest
from .production_run import Evidence, Generation, GenerationQuote, PaidOperation, Status


def _require_loss_without_results(reason: str | None, known: bool) -> None:
    if reason is not None:
        if not reason.strip():
            raise ValueError("Permanent delivery loss needs a reason.")
        if known:
            raise ValueError("Record loss against the identified results.")


@dataclass(frozen=True)
class GenerationReport:
    """An absent final set can remain unknown even after permanent loss."""

    evidence: Evidence | None
    result_ids: tuple[str, ...] | None = None
    delivery_loss: str | None = None

    def __post_init__(self) -> None:
        _require_loss_without_results(self.delivery_loss, self.result_ids is not None)


@dataclass(frozen=True)
class Recording:
    result_id: str
    take_id: str | None = None
    unavailable: str | None = None

    def __post_init__(self) -> None:
        if self.take_id is not None and not self.take_id.strip():
            raise ValueError("A saved recording needs a take identity.")
        if self.unavailable is not None and not self.unavailable.strip():
            raise ValueError("A permanent loss needs a reason.")
        if self.take_id is not None and self.unavailable is not None:
            raise ValueError("A saved recording is already available.")
        if not self.result_id.strip():
            raise ValueError("A recording needs a result identity.")


def _require_distinct_recordings(recordings: tuple[Recording, ...]) -> None:
    results: set[str] = set()
    takes: set[str] = set()
    for recording in recordings:
        if recording.result_id in results:
            raise ValueError("Each recording needs a distinct result.")
        results.add(recording.result_id)
        if recording.take_id is not None:
            if recording.take_id in takes:
                raise ValueError("Each saved recording needs a distinct take.")
            takes.add(recording.take_id)


@dataclass(frozen=True)
class GenerationProgress:
    run_id: str
    request: GenerationRequest
    operation: PaidOperation
    recordings: tuple[Recording, ...] | None = None
    delivery_loss: str | None = None

    def __post_init__(self) -> None:
        work = self.operation.reservation.work
        if not isinstance(work, Generation):
            raise ValueError("Progress requires a generation operation.")
        _require_loss_without_results(self.delivery_loss, self.recordings is not None)
        if (
            self.recordings is not None or self.delivery_loss is not None
        ) and not self.operation.evidence.status.accepted:
            raise ValueError("Only accepted work can report recordings.")
        if self.recordings is not None:
            if len(self.recordings) > work.choices:
                raise ValueError("Results exceed the requested choices.")
            _require_distinct_recordings(self.recordings)

    def begin_submission(self, quote: GenerationQuote) -> Self:
        """Allow one submission and hold its cost and attempts until acceptance is known."""
        self._require_fresh_reservation(quote)
        return self.advance(GenerationReport(Evidence(Status.UNCERTAIN)))

    def reject_unsubmitted(self, quote: GenerationQuote) -> Self:
        """A local refusal says nothing about work another caller may have sent."""
        self._require_fresh_reservation(quote)
        return self.advance(GenerationReport(Evidence(Status.REJECTED)))

    def _require_fresh_reservation(self, quote: GenerationQuote) -> None:
        reservation = self.operation.reservation
        if (
            self.request != quote.request
            or reservation.work != quote.work
            or reservation.price != quote.price
        ):
            raise ValueError("The quote differs from the admitted request.")
        if self.operation.evidence.status is not Status.RESERVED:
            raise ValueError("This request no longer has a fresh reservation.")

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
        return (
            not status.rejected
            and self.recordings is None
            and self.delivery_loss is None
        )

    @property
    def outstanding(self) -> bool:
        return self.needs_report or bool(self.pending)

    def _reported_operation(self, evidence: Evidence | None) -> PaidOperation:
        operation = self.operation
        if evidence is None:
            return operation
        if (
            evidence.job_id is not None
            and evidence.job_id == operation.evidence.job_id
            and evidence.charge is not None
            and operation.disputes(evidence.charge)
        ):
            return replace(
                operation, disputed_charge=operation.disputed_charge or evidence.charge
            )
        return operation.record(evidence)

    def advance(self, report: GenerationReport) -> Self:
        """Combine evidence for this operation. Immediate replay is idempotent.

        After acceptance, a valid results-only report and a valid receipt
        report without results commute. Each preserves the other's facts,
        even when the receipt records a dispute. Before acceptance, results
        alone fail. A stale uncertainty report fails after acceptance.

        Loss commutes with a receipt too. Without a final list, loss ends
        delivery with the result set still unknown. With one, it retires
        only pending recordings. A stale final list cannot reopen delivery.

        Order matters between competing reports. The first final list fixes
        retrieval order, so (b, a) then (a, b) keeps b first. For a known
        job, the first admissible debit stands. A different amount explicitly
        citing that job is disputed. Replay never restores permission to send.
        """
        operation = self._reported_operation(report.evidence)
        recordings = self.recordings
        if report.delivery_loss is not None and recordings is not None:
            recordings = tuple(
                replace(r, unavailable=report.delivery_loss)
                if r.take_id is None and r.unavailable is None
                else r
                for r in recordings
            )
            return replace(self, operation=operation, recordings=recordings)
        if report.result_ids is not None:
            if recordings is None:
                recordings = tuple(
                    Recording(identity) for identity in dict.fromkeys(report.result_ids)
                )
            elif {r.result_id for r in recordings} != set(report.result_ids):
                raise ValueError("Conflicting final result identities.")
        return replace(
            self,
            operation=operation,
            recordings=recordings,
            delivery_loss=self.delivery_loss or report.delivery_loss,
        )
