from dataclasses import dataclass
from enum import StrEnum

from bible_music.app.view_validation import View


@dataclass(frozen=True)
class AllowanceView(View):
    attempts_per_song: int
    remaining: int
    budget_billionths: int
    settled_billionths: int
    reserved_billionths: int
    available_billionths: int
    calculated_billionths: int = 0
    overrun_billionths: int = 0


@dataclass(frozen=True)
class GenerationProgressView(View):
    run_id: str
    operation_id: str
    arrangement_id: str
    revision: str
    performances: int
    status: str
    held_billionths: int
    charge_billionths: int | None
    awaiting_results: bool
    pending: tuple[str, ...]
    take_ids: tuple[str, ...]
    failures: tuple[str, ...]
    outstanding: bool
    calculated_billionths: int
    price_billionths: int
    price_basis: str
    disputed_charge_billionths: int | None = None


@dataclass(frozen=True)
class GenerationHistoryEntryView(View):
    progress: GenerationProgressView
    can_resume: bool


@dataclass(frozen=True)
class GenerationHistoryView(View):
    entries: tuple[GenerationHistoryEntryView, ...]


@dataclass(frozen=True)
class RequestPreviewView(View):
    arrangement_id: str
    revision: str
    provider: str
    engine: str
    model: str | None
    settings: str
    prompt: str | None
    lyrics: str


class OfferKind(StrEnum):
    FREE = "free"
    INSPECTION_ONLY = "inspection only"
    QUOTED = "quoted"
    UNAVAILABLE = "unavailable"


@dataclass(frozen=True)
class GenerationOfferView(View):
    kind: OfferKind
    performances: int
    price_billionths: int | None
    allowance: AllowanceView | None
    refusal: str | None = None
    preview: RequestPreviewView | None = None
    confirmation: str | None = None
    price_basis: str = "maximum"

    @property
    def eligible(self) -> bool:
        """The saved run permits this proposal. New limits still need consent."""
        return self.refusal is None


@dataclass(frozen=True)
class GenerationInspectionView(View):
    offer: GenerationOfferView
    history: GenerationHistoryView


@dataclass(frozen=True)
class DueGenerationView(View):
    run_id: str
    operation_id: str


@dataclass(frozen=True)
class RecoveryScheduleView(View):
    due: tuple[DueGenerationView, ...]
    wake_at_ms: int | None


@dataclass(frozen=True)
class RecoveryCheckView(View):
    """A stale wake-up can finish without attempting recovery."""

    progress: GenerationProgressView | None


@dataclass(frozen=True)
class BatchAuthorityView(View):
    objective_id: str
    commissioned: int
    held: int
    remaining: int
    delegated: bool
    interventions: tuple[str, ...]
    closed: bool


@dataclass(frozen=True)
class BatchInspectionView(View):
    authority: BatchAuthorityView
    offer: GenerationOfferView
