from dataclasses import dataclass

from bible_music.app.view_validation import View


@dataclass(frozen=True)
class AllowanceView(View):
    attempts_per_song: int
    remaining: int
    budget_mills: int
    spent_mills: int
    reserved_mills: int
    available_mills: int


@dataclass(frozen=True)
class GenerationProgressView(View):
    run_id: str
    operation_id: str
    arrangement_id: str
    revision: str
    performances: int
    status: str
    held_mills: int
    charge_mills: int | None
    awaiting_results: bool
    pending: tuple[str, ...]
    take_ids: tuple[str, ...]
    failures: tuple[str, ...]
    outstanding: bool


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
    maximum_mills: int | None
    allowance: AllowanceView | None
    operations: tuple[GenerationProgressView, ...] = ()
    unavailable: str = ""
    preview: RequestPreviewView | None = None
    confirmation: str | None = None
