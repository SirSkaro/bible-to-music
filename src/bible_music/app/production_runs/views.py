from dataclasses import dataclass

from bible_music.app.view_validation import View
from bible_music.app.views import SongPassageView, TakeAudioReferenceView


@dataclass(frozen=True)
class SongAttemptsView(View):
    song: SongPassageView
    used: int
    held: int
    remaining: int


@dataclass(frozen=True)
class PaidOperationView(View):
    operation_id: str
    price_billionths: int
    status: str
    job_id: str | None
    charge_billionths: int | None
    kind: str
    song: SongPassageView | None
    choices: int
    audio: TakeAudioReferenceView | None
    price_basis: str
    disputed_charge_billionths: int | None = None


@dataclass(frozen=True)
class TakeRepairsView(View):
    take_id: str
    used: int
    held: int
    remaining: int


@dataclass(frozen=True)
class ProductionRunView(View):
    run_id: str
    budget_billionths: int
    attempts_per_song: int
    repairs_per_take: int
    spent_billionths: int
    calculated_billionths: int
    settled_billionths: int
    reserved_billionths: int
    available_billionths: int
    overrun_billionths: int
    attempts: tuple[SongAttemptsView, ...]
    repairs: tuple[TakeRepairsView, ...]
    operations: tuple[PaidOperationView, ...]
