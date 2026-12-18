from dataclasses import dataclass

from bible_music.app.view_validation import View


@dataclass(frozen=True)
class GeneratedTakesView(View):
    take_ids: tuple[str, ...]
    failures: tuple[str, ...] = ()


@dataclass(frozen=True)
class AllowanceView(View):
    attempts_per_song: int
    remaining: int


@dataclass(frozen=True)
class GenerationOfferView(View):
    performances: int
    maximum_cents: int
    available_cents: int
    allowance: AllowanceView | None
