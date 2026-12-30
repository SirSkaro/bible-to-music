"""Presentation of generation offers, consent and previous requests."""

from copy import replace
from typing import NamedTuple, Optional, Self


def _noun(singular: str, count: int) -> str:
    return singular if count == 1 else f"{singular}s"


def _usd(billionths: int) -> str:
    dollars, fraction = divmod(billionths, 1_000_000_000)
    digits = f"{fraction:09d}".rstrip("0").ljust(2, "0")
    return f"${dollars}.{digits}"


class Allowance(NamedTuple):
    limit: int
    remaining: int
    budget_billionths: int
    settled_billionths: int
    reserved_billionths: int
    available_billionths: int
    calculated_billionths: int = 0
    overrun_billionths: int = 0

    def describe(self) -> str:
        shortfall = (
            f" · {_usd(self.overrun_billionths)} over budget"
            if self.overrun_billionths
            else ""
        )
        return (
            f"Run · {_usd(self.budget_billionths)} cap · {_usd(self.settled_billionths)} settled"
            f" · {_usd(self.calculated_billionths)} calculated"
            f" · {_usd(self.reserved_billionths)} reserved · {_usd(self.available_billionths)} available{shortfall}"
        )


class GenerationResult(NamedTuple):
    run_id: str
    operation_id: str
    arrangement_id: str
    revision: str
    performances: int
    status: str
    held_billionths: int
    charge_billionths: Optional[int]
    awaiting_results: bool
    pending: int
    take_ids: tuple[str, ...]
    failures: tuple[str, ...]
    outstanding: bool
    calculated_billionths: int
    price_billionths: int
    price_basis: str
    disputed_charge_billionths: Optional[int] = None

    @property
    def progress(self) -> str:
        approval = f"Arrangement {self.arrangement_id} · revision {self.revision}"
        return self._with_receipt_warning(
            f"{approval} · {self._billing()} · {self._recordings()}"
        )

    def _with_receipt_warning(self, summary: str) -> str:
        disputed = self.disputed_charge_billionths
        if disputed is None:
            return summary
        return f"{summary} · Conflicting receipt of {_usd(disputed)} excluded from spending."

    def _billing(self) -> str:
        if self.status == "REJECTED":
            return "Rejected · reservation released"
        if self.charge_billionths is not None:
            return (
                f"{_usd(self.charge_billionths)} settled · "
                f"{_usd(self.price_billionths)} {self.price_basis}"
            )
        if self.status == "ACCEPTED":
            return f"{_usd(self.calculated_billionths)} calculated from the {self.price_basis}"
        return f"Acceptance unknown · {_usd(self.held_billionths)} reserved"

    def _recordings(self) -> str:
        if self.awaiting_results:
            return "Awaiting results"
        unit = _noun("recording", self.performances)
        summary = f"{len(self.take_ids)} of {self.performances} {unit} saved"
        if self.pending:
            noun = _noun("recording", self.pending)
            summary += f" · {self.pending} {noun} to retrieve"
        return " ".join((summary, *self.failures))

    @property
    def outcome(self) -> str:
        count = self.performances
        saved = len(self.take_ids)
        if saved:
            noun = _noun("take", saved)
            status = f"Saved {noun} {', '.join(self.take_ids)}"
            if saved < count:
                status += f" · {saved} of {count} recordings available"
        elif self.status == "REJECTED":
            status = "Generation rejected · reservation released"
        elif self.outstanding:
            status = "Generation pending"
        else:
            unit = _noun("attempt", count)
            status = f"No usable recordings · {count} {unit} used"
        return self._with_receipt_warning(" ".join((status, *self.failures)))


class HistoryEntry(NamedTuple):
    result: GenerationResult
    can_resume: bool

    @property
    def label(self) -> str:
        state = "Outstanding" if self.result.outstanding else "Finished"
        return f"{state} · Request {self.result.operation_id}"

    @property
    def progress(self) -> str:
        summary = self.result.progress
        if self.result.outstanding and not self.can_resume:
            return f"{summary} · Restore the original generator to resume."
        return summary


class RequestPreview(NamedTuple):
    arrangement_id: str
    revision: str
    provider: str
    engine: str
    model: Optional[str]
    settings: str
    prompt: Optional[str]
    lyrics: str

    def describe(self, performances: int, notice: str) -> str:
        noun = _noun("performance", performances)
        prompt = f"Prompt\n{self.prompt}\n\n" if self.prompt is not None else ""
        return (
            f"Approved arrangement · {self.arrangement_id} · revision {self.revision}\n"
            f"{self.provider} · {self.engine} · {self.model + ' · ' if self.model else ''}"
            f"{performances} {noun}\n{self.settings}\n"
            f"{notice}\n\n"
            f"{prompt}Lyrics\n{self.lyrics}"
        )


class GenerationConsent(NamedTuple):
    attempts_per_song: int
    budget_billionths: int
    confirmation: Optional[str]
    automatic_review: bool = False


class Offer(NamedTuple):
    kind: str
    performances: int
    price_billionths: Optional[int]
    allowance: Optional[Allowance]
    refusal: Optional[str] = None
    preview: Optional[RequestPreview] = None
    confirmation: Optional[str] = None
    price_basis: str = "maximum"

    @property
    def requires_review(self) -> bool:
        return self.kind == "quoted"

    @property
    def request_preview(self) -> str:
        if not self.preview:
            return ""
        notice = (
            "Review before authorizing."
            if self.requires_review
            else "Offline preview only."
        )
        return self.preview.describe(
            self.performances, f"{notice} Nothing submitted or reserved."
        )

    @property
    def estimated(self) -> bool:
        return self.price_basis == "estimate"

    @property
    def spoken(self) -> bool:
        return self.kind == "free"

    def restriction(self, allowance: Allowance, inspecting: bool) -> str:
        if self.refusal is not None:
            return self.refusal
        if self.allowance is None:
            if self.performances > allowance.remaining:
                return "Insufficient attempts."
            if (
                self.price_billionths is not None
                and self.price_billionths > allowance.available_billionths
            ):
                return "Insufficient run budget."
        if self.requires_review and not inspecting:
            return "Open Request preview to authorize"
        return ""

    def action(self) -> str:
        if self.requires_review and self.price_billionths is not None:
            noun = _noun("performance", self.performances)
            price = _usd(self.price_billionths)
            terms = f"{price} estimate" if self.estimated else f"up to {price}"
            return f"Authorize {self.performances} {noun} · {terms}"
        verb = "Start run and generate" if self.allowance is None else "Generate"
        noun = _noun("take", self.performances)
        return f"{verb} {noun}"

    def describe(self, allowance: Allowance, inspecting: bool) -> str:
        noun = _noun("performance", self.performances)
        unit = _noun("attempt", allowance.remaining)
        details = []
        reason = self.restriction(allowance, inspecting)
        if reason:
            details.append(reason)
        if self.performances:
            kind = "spoken " if self.spoken else ""
            details.append(f"{self.performances} {kind}{noun}")
            details.append(
                "Maximum unknown"
                if self.price_billionths is None
                else f"{_usd(self.price_billionths)} {self.price_basis}"
            )
            if self.estimated:
                details.append("The actual charge may differ")
        details.append(f"{allowance.remaining} {unit} remaining")
        return " · ".join(details) + "\n" + allowance.describe()


class GenerationInspection(NamedTuple):
    offer: Offer
    operations: tuple[HistoryEntry, ...]


class GenerationVm(NamedTuple):
    offer: str
    attempts: int
    limits_editable: bool
    generate_label: str
    generate_enabled: bool
    status: str
    request_preview: str
    speech_available: bool
    proposed_cap_cents: int
    inspecting: bool
    operation_labels: tuple[str, ...]
    selected: int
    progress: str
    can_resume: bool
    automatic_review: bool


class GenerationState(NamedTuple):
    """One approval's generation controls within the editor's busy/close lifecycle."""

    offer: Optional[Offer] = None
    operations: tuple[HistoryEntry, ...] = ()
    selected: Optional[int] = None
    attempts: int = 3
    proposed_cap_cents: int = 0
    inspecting: bool = False
    status: str = ""
    automatic_review: bool = False

    def inspected(self, inspection: GenerationInspection) -> Self:
        operations = inspection.operations
        selected = len(operations) - 1 if operations else None
        if not self.operations:
            for index, operation in enumerate(operations):
                if operation.result.outstanding:
                    selected = index
        elif len(self.operations) == len(operations):
            selected = self.selected
        return replace(
            self,
            offer=inspection.offer,
            operations=operations,
            selected=selected,
            inspecting=False,
        )

    def refreshed(
        self, previous: Self, changes: dict[tuple[str, str], GenerationResult]
    ) -> Self:
        state = replace(
            self, inspecting=previous.inspecting and self.offer == previous.offer
        )
        if self.selection:
            selected = self.selection.result
            result = changes.get((selected.run_id, selected.operation_id))
            if result:
                return replace(state, status=result.outcome)
        return state

    def inspection_failed(self, reason: str) -> Self:
        return GenerationState(status=f"{self.status} {reason}".strip())

    def select(self, index: int) -> Self:
        return replace(
            self, selected=index if 0 <= index < len(self.operations) else None
        )

    @property
    def selection(self) -> Optional[HistoryEntry]:
        return None if self.selected is None else self.operations[self.selected]

    @property
    def recovery(self) -> Optional[GenerationResult]:
        operation = self.selection
        return operation.result if operation and operation.can_resume else None

    @property
    def limits_editable(self) -> bool:
        return self.offer is not None and self.offer.allowance is None

    def set_attempts(self, attempts: int) -> Self:
        return replace(self, attempts=attempts) if self.limits_editable else self

    def set_cap_cents(self, cap: int) -> Self:
        return replace(self, proposed_cap_cents=cap) if self.limits_editable else self

    def inspect_request(self, inspecting: bool) -> Self:
        if self.offer and self.offer.preview:
            return replace(self, inspecting=inspecting)
        return self

    def allowance(self) -> Allowance:
        if self.offer and self.offer.allowance:
            return self.offer.allowance
        budget = 10_000_000 * self.proposed_cap_cents
        return Allowance(
            limit=self.attempts,
            remaining=self.attempts,
            budget_billionths=budget,
            settled_billionths=0,
            reserved_billionths=0,
            available_billionths=budget,
        )

    def consent(self) -> Optional[GenerationConsent]:
        current = self.allowance()
        if not self.offer or self.offer.restriction(current, self.inspecting):
            return None
        return GenerationConsent(
            attempts_per_song=current.limit,
            budget_billionths=current.budget_billionths,
            confirmation=self.offer.confirmation,
            automatic_review=self.automatic_review,
        )

    def view(self, *, busy: bool) -> GenerationVm:
        current = self.allowance()
        operation = self.selection
        return GenerationVm(
            offer=self.offer.describe(current, self.inspecting) if self.offer else "",
            attempts=current.limit,
            limits_editable=not busy and self.limits_editable,
            generate_label=self.offer.action() if self.offer else "",
            generate_enabled=not busy and self.consent() is not None,
            status=self.status,
            request_preview=self.offer.request_preview if self.offer else "",
            speech_available=self.offer is not None and self.offer.spoken,
            proposed_cap_cents=self.proposed_cap_cents,
            inspecting=self.inspecting,
            operation_labels=tuple(item.label for item in self.operations),
            selected=self.selected if self.selected is not None else -1,
            progress=operation.progress if operation else "",
            can_resume=self.recovery is not None,
            automatic_review=self.automatic_review,
        )
