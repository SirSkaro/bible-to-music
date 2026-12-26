from dataclasses import dataclass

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
class RequestPreviewView(View):
    arrangement_id: str
    revision: str
    provider: str
    engine: str
    model: str | None
    performances: int
    settings: str
    prompt: str | None
    lyrics: str


@dataclass(frozen=True)
class GenerationOfferView(View):
    performances: int
    price_billionths: int | None
    allowance: AllowanceView | None
    operations: tuple[GenerationProgressView, ...] = ()
    unavailable: str = ""
    preview: RequestPreviewView | None = None
    confirmation: str | None = None
    price_basis: str = "maximum"
