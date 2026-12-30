"""Presentation of intentions, independent of the manual request controls."""

from typing import NamedTuple

from .generation_presenter import Allowance, Offer, _noun, _usd


class Generator(NamedTuple):
    provider: str
    engine: str
    model: str | None

    @property
    def label(self) -> str:
        return " · ".join(part for part in self if part)


class Batch(NamedTuple):
    arrangement_id: str
    revision: str
    generator: Generator
    count: int
    automatic_review: bool

    @property
    def arrangement(self) -> str:
        return f"Arrangement {self.arrangement_id} · revision {self.revision}"

    def describe(self, delegated: bool) -> str:
        status = "Delegated" if delegated else "No work authorized"
        unit = "performances" if self.count > 1 else "performance"
        review = "Automatic blind review" if self.automatic_review else "Manual review"
        return (
            f"{self.count} {unit} · {self.generator.label} · {review}\n"
            f"{self.arrangement} · {status}"
        )


class DelegationConsent(NamedTuple):
    objective_id: str
    attempts_per_song: int
    budget_billionths: int
    confirmation: str


class BatchOffer(NamedTuple):
    objective_id: str
    commissioned: int
    held: int
    remaining: int
    delegated: bool
    offer: Offer
    interventions: tuple[str, ...] = ()
    closed: bool = False

    @property
    def preview(self) -> str:
        if self.delegated and self.offer.preview:
            return self.offer.preview.describe(
                self.offer.performances, "Delegated input"
            )
        return self.offer.request_preview

    def describe(self, allowance: Allowance) -> str:
        offer = self.offer
        details = [
            f"{self.commissioned} commissioned · {self.held} held · {self.remaining} remaining"
        ]
        if offer.price_billionths is not None:
            unit = _noun("performance", offer.performances)
            price = _usd(offer.price_billionths)
            details.append(
                f"Per request · {offer.performances} {unit} · {price} {offer.price_basis} ceiling"
            )
            if offer.estimated:
                details.append("The actual charge may differ.")
        attempts = _noun("attempt", allowance.remaining)
        details.append(
            f"{allowance.remaining} {attempts} remaining · {allowance.describe()}"
        )
        if offer.allowance is None:
            details.append("Set the proposed run limits on the Arrangement tab.")
        reason = offer.restriction(allowance, inspecting=True)
        if reason:
            details.append(reason)
        return "\n".join(details)


class ObjectiveInspection(NamedTuple):
    preferred: Generator
    saved: Batch | None
    batch: BatchOffer | None = None


class ObjectiveVm(NamedTuple):
    arrangement: str
    generator: str
    count: int
    automatic_review: bool
    can_save: bool
    saved: str
    error: str
    authority: str
    preview: str
    action: str
    can_commission: bool
    interventions: tuple[str, ...]
    notice: str


class ObjectiveState(NamedTuple):
    draft: Batch | None = None
    saved: Batch | None = None
    error: str = ""
    batch: BatchOffer | None = None

    @classmethod
    def opened(
        cls, arrangement_id: str, revision: str, inspection: ObjectiveInspection
    ) -> "ObjectiveState":
        previous = inspection.saved
        return cls(
            Batch(
                arrangement_id,
                revision,
                inspection.preferred,
                previous.count if previous else 1,
                previous.automatic_review if previous else False,
            ),
            previous,
            batch=inspection.batch,
        )

    @property
    def changed(self) -> bool:
        return self.draft is not None and self.draft != self.saved

    @property
    def can_save(self) -> bool:
        return self.changed or bool(self.batch and self.batch.closed)

    def _notice(self) -> str:
        if self.batch and self.batch.closed:
            return "Saving a new objective starts no work. Existing work continues."
        if self.changed and self.saved:
            return "Saving replaces the current objective and ends its authority for new requests. Existing work continues."
        if self.batch and self.batch.interventions:
            return "Batch controls affect future requests only. Existing work continues. Resuming starts no purchase."
        return "Saving starts no work and reserves no funds or attempts."

    def permitted(self, proposed: Allowance) -> BatchOffer | None:
        batch = self.batch
        if not batch or self.changed:
            return None
        offer = batch.offer
        if offer.restriction(offer.allowance or proposed, inspecting=True):
            return None
        return batch if batch.delegated or offer.confirmation else None

    def view(self, proposed: Allowance) -> ObjectiveVm:
        draft = self.draft
        batch = self.batch
        delegated = bool(batch and batch.delegated)
        preview = batch.preview if batch else ""

        return ObjectiveVm(
            draft.arrangement if draft else "",
            draft.generator.label if draft else "",
            draft.count if draft else 1,
            draft.automatic_review if draft else False,
            self.can_save,
            self.saved.describe(delegated) if self.saved else "",
            self.error,
            batch.describe(batch.offer.allowance or proposed) if batch else "",
            preview,
            "Next request" if delegated else "Delegate batch and start first request",
            self.permitted(proposed) is not None,
            batch.interventions if batch else (),
            self._notice(),
        )
