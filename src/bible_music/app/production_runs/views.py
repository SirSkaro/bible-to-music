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
    price_mills: int
    status: str
    job_id: str | None
    charge_mills: int | None
    kind: str
    song: SongPassageView | None
    choices: int
    audio: TakeAudioReferenceView | None
    price_basis: str


@dataclass(frozen=True)
class TakeRepairsView(View):
    take_id: str
    used: int
    held: int
    remaining: int


@dataclass(frozen=True)
class ProductionRunView(View):
    run_id: str
    budget_mills: int
    attempts_per_song: int
    repairs_per_take: int
    spent_mills: int
    calculated_mills: int
    settled_mills: int
    reserved_mills: int
    available_mills: int
    overrun_mills: int
    attempts: tuple[SongAttemptsView, ...]
    repairs: tuple[TakeRepairsView, ...]
    operations: tuple[PaidOperationView, ...]
