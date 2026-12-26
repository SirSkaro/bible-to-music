"""The production run holds the full cost and all requested slots together."""

from dataclasses import dataclass, replace
from enum import Enum, StrEnum, auto
from typing import Self
from uuid import uuid4

from .generation_request import GenerationRequest
from .recording_storage import WorkspaceRecordingStorage
from .scripture import SongPassage
from .take import AudioRevisionRef
from .usd import USD, ZERO_USD


def _require_count(value: int | None, name: str) -> None:
    if not isinstance(value, int) or isinstance(value, bool) or value < 0:
        raise ValueError(f"{name} must be a known nonnegative whole number.")


@dataclass(frozen=True)
class RunLimits:
    budget: USD
    attempts_per_song: int
    repairs_per_take: int

    def __post_init__(self) -> None:
        if not isinstance(self.budget, USD):
            raise ValueError("Run budget requires an exact USD amount.")
        _require_count(self.attempts_per_song, "Attempts per song passage")
        _require_count(self.repairs_per_take, "Repairs per take")

    def require_capacity(self, quote: "GenerationQuote") -> None:
        _require_capacity(quote, self.attempts_per_song, self.budget)


@dataclass(frozen=True)
class Usage:
    limit: int
    used: int
    held: int

    @property
    def remaining(self) -> int:
        return self.limit - self.used - self.held


@dataclass(frozen=True)
class Generation:
    song: SongPassage
    choices: int

    def __post_init__(self) -> None:
        if not isinstance(self.song, SongPassage):
            raise ValueError("Generation needs an exact song passage.")
        _require_count(self.choices, "Performance choices")
        if not self.choices:
            raise ValueError("Generation needs one or more choices.")


class PriceBasis(StrEnum):
    MAXIMUM = "maximum"
    ESTIMATE = "estimate"


@dataclass(frozen=True)
class RequestPrice:
    """The whole request, including required checks and retrieval."""

    amount: USD
    basis: PriceBasis = PriceBasis.MAXIMUM

    def __post_init__(self) -> None:
        if not isinstance(self.amount, USD):
            raise ValueError("Request price requires an exact USD amount.")
        if not isinstance(self.basis, PriceBasis):
            raise ValueError("Identify the price as a maximum or an estimate.")

    def forbids(self, charge: USD) -> bool:
        return self.basis is PriceBasis.MAXIMUM and charge > self.amount


@dataclass(frozen=True)
class GenerationQuote:
    """All choices of this exact prepared request at the inspected price."""

    request: GenerationRequest
    work: Generation
    price: RequestPrice

    def __post_init__(self) -> None:
        if not isinstance(self.request, GenerationRequest) or not isinstance(
            self.work, Generation
        ):
            raise ValueError(
                "A quote requires a generation request and its performance choices."
            )
        if not isinstance(self.price, RequestPrice):
            raise ValueError("A known request price is required.")


def _require_capacity(quote: GenerationQuote, remaining: int, available: USD) -> None:
    if quote.work.choices > remaining:
        raise ValueError("Insufficient attempts for this song passage.")
    if quote.price.amount > available:
        raise ValueError("Insufficient run budget.")


@dataclass(frozen=True)
class ArtistRequest:
    """An artist proposal can precede any approved song passage."""


def _require_audio(audio: AudioRevisionRef) -> None:
    if (
        not isinstance(audio, AudioRevisionRef)
        or not audio.take_id.strip()
        or not audio.revision.strip()
    ):
        raise ValueError("Specify an exact audio revision.")


@dataclass(frozen=True)
class Listening:
    audio: AudioRevisionRef

    def __post_init__(self) -> None:
        _require_audio(self.audio)


@dataclass(frozen=True)
class RegionRepair:
    parent: AudioRevisionRef

    def __post_init__(self) -> None:
        _require_audio(self.parent)


BillableWork = Generation | ArtistRequest | Listening | RegionRepair


@dataclass(frozen=True)
class Reservation:
    operation_id: str
    price: RequestPrice
    work: BillableWork

    def __post_init__(self) -> None:
        if not isinstance(self.work, BillableWork):
            raise ValueError("A reservation needs known billable work.")
        if not self.operation_id.strip():
            raise ValueError("A reservation needs an operation identity.")
        if not isinstance(self.price, RequestPrice):
            raise ValueError("A known request price is required.")


class Status(Enum):
    RESERVED = auto()
    UNCERTAIN = auto()
    REJECTED = auto()
    ACCEPTED = auto()
    SETTLED = auto()

    @property
    def rejected(self) -> bool:
        return self is Status.REJECTED

    @property
    def accepted(self) -> bool:
        return self in (Status.ACCEPTED, Status.SETTLED)


@dataclass(frozen=True)
class Evidence:
    status: Status
    job_id: str | None = None
    charge: USD | None = None

    def __post_init__(self) -> None:
        if self.job_id is not None and (
            not self.job_id.strip() or not self.status.accepted
        ):
            raise ValueError("A provider job needs an identity.")
        if self.status is Status.SETTLED:
            if not isinstance(self.charge, USD):
                raise ValueError("The confirmed charge requires an exact USD amount.")
        elif self.charge is not None:
            raise ValueError("Only settlement can confirm a charge.")

    def contradicts_debit(self, charge: USD) -> bool:
        return self.charge is not None and self.charge != charge

    def supplement(self, report: Self) -> Self:
        """A receipt fixes the debit. The first job ID can still arrive later."""
        if self.status.rejected and not report.status.rejected:
            raise ValueError("Rejection is final.")
        if self.status.accepted and not report.status.accepted:
            raise ValueError("An accepted operation cannot release its slots.")
        if report.status is Status.RESERVED:
            raise ValueError("A reservation is not provider evidence.")
        if self.job_id is not None and report.job_id not in (None, self.job_id):
            raise ValueError("Conflicting provider job identity.")
        if report.charge is not None and self.contradicts_debit(report.charge):
            raise ValueError("The final charge cannot change.")
        confirmed = self if self.charge is not None else report
        return replace(confirmed, job_id=self.job_id or report.job_id)


@dataclass(frozen=True)
class PaidOperation:
    reservation: Reservation
    evidence: Evidence = Evidence(Status.RESERVED)
    disputed_charge: USD | None = None

    def __post_init__(self) -> None:
        charge = self.evidence.charge
        if charge is not None and self.reservation.price.forbids(charge):
            raise ValueError("Confirmed charge exceeds the reserved maximum.")

        if self.disputed_charge is not None and (
            self.evidence.job_id is None
            or not isinstance(self.disputed_charge, USD)
            or not self.disputes(self.disputed_charge)
        ):
            raise ValueError(
                "A disputed charge requires a known job and conflicting receipt."
            )

    def disputes(self, charge: USD) -> bool:
        price = self.reservation.price
        return price.forbids(charge) or self.evidence.contradicts_debit(charge)

    @property
    def held(self) -> USD:
        if self.evidence.status in (Status.RESERVED, Status.UNCERTAIN):
            return self.reservation.price.amount
        return ZERO_USD

    @property
    def calculated(self) -> USD:
        return (
            self.reservation.price.amount
            if self.evidence.status is Status.ACCEPTED
            else ZERO_USD
        )

    @property
    def authorized(self) -> USD:
        """A provider overcharge is spending evidence, never extra authority."""
        if self.evidence.charge is not None:
            return min(self.evidence.charge, self.reservation.price.amount)
        return (
            ZERO_USD if self.evidence.status.rejected else self.reservation.price.amount
        )

    def count(self, current: Usage, slots: int) -> Usage:
        if self.evidence.status.accepted:
            return replace(current, used=current.used + slots)
        if self.evidence.status.rejected:
            return current
        return replace(current, held=current.held + slots)

    def record(self, evidence: Evidence) -> Self:
        return replace(self, evidence=self.evidence.supplement(evidence))


@dataclass(frozen=True)
class ProductionRun:
    run_id: str
    limits: RunLimits
    operations: tuple[PaidOperation, ...]

    def __post_init__(self) -> None:
        if not self.run_id.strip():
            raise ValueError("A production run needs a run identity.")
        seen: set[str] = set()
        for op in self.operations:
            identity = op.reservation.operation_id
            if identity in seen:
                raise ValueError(
                    "Operation already recorded. Reconcile the original request."
                )
            seen.add(identity)
        if (
            sum((op.authorized for op in self.operations), ZERO_USD)
            > self.limits.budget
        ):
            raise ValueError("Insufficient run budget.")
        attempts = self.attempts
        if len({song.plan_revision for song in attempts}) > 1:
            raise ValueError(
                "Generation in one run requires the same passage plan revision."
            )
        if any(count.remaining < 0 for count in attempts.values()):
            raise ValueError("Insufficient attempts for this song passage.")
        if any(count.remaining < 0 for count in self.repairs.values()):
            raise ValueError("Insufficient repair allowance for this take.")

    @classmethod
    def create(cls, limits: RunLimits) -> Self:
        return cls(uuid4().hex, limits, ())

    @classmethod
    def reconstitute(
        cls, run_id: str, limits: RunLimits, operations: tuple[PaidOperation, ...]
    ) -> Self:
        return cls(run_id, limits, operations)

    @property
    def reserved(self) -> USD:
        return sum((op.held for op in self.operations), ZERO_USD)

    @property
    def spent(self) -> USD:
        return self.calculated + self.settled

    @property
    def calculated(self) -> USD:
        return sum((op.calculated for op in self.operations), ZERO_USD)

    @property
    def settled(self) -> USD:
        return sum((op.evidence.charge or ZERO_USD for op in self.operations), ZERO_USD)

    @property
    def available(self) -> USD:
        return self.limits.budget.excess_over(self.spent + self.reserved)

    @property
    def overrun(self) -> USD:
        return (self.spent + self.reserved).excess_over(self.limits.budget)

    @property
    def attempts(self) -> dict[SongPassage, Usage]:
        attempts: dict[SongPassage, Usage] = {}
        for op in self.operations:
            generation = op.reservation.work
            if not isinstance(generation, Generation):
                continue
            current = attempts.get(
                generation.song, Usage(self.limits.attempts_per_song, 0, 0)
            )
            attempts[generation.song] = op.count(current, generation.choices)
        return attempts

    def remaining_attempts(self, song: SongPassage) -> int:
        usage = self.attempts.get(song)
        return usage.remaining if usage else self.limits.attempts_per_song

    def require_capacity(self, quote: GenerationQuote) -> None:
        """Explain a shortfall at inspection. Only reserve can grant authority."""
        _require_capacity(
            quote, self.remaining_attempts(quote.work.song), self.available
        )

    @property
    def repairs(self) -> dict[str, Usage]:
        repairs: dict[str, Usage] = {}
        for op in self.operations:
            repair = op.reservation.work
            if isinstance(repair, RegionRepair):
                take = repair.parent.take_id
                current = repairs.get(take, Usage(self.limits.repairs_per_take, 0, 0))
                repairs[take] = op.count(current, 1)
        return repairs

    def reserve(
        self, reservation: Reservation, storage: WorkspaceRecordingStorage
    ) -> Self:
        if isinstance(reservation.work, Generation) and not storage.admits_new_take:
            raise ValueError("Workspace recording limit reached.")
        if reservation.price.amount > self.available:
            raise ValueError("Insufficient run budget.")
        return replace(self, operations=(*self.operations, PaidOperation(reservation)))

    def operation(self, operation_id: str) -> PaidOperation:
        for op in self.operations:
            if op.reservation.operation_id == operation_id:
                return op
        raise KeyError(operation_id)

    def record(self, operation_id: str, evidence: Evidence) -> Self:
        current = self.operation(operation_id)
        updated = current.record(evidence)
        return replace(
            self,
            operations=tuple(
                updated if op is current else op for op in self.operations
            ),
        )
