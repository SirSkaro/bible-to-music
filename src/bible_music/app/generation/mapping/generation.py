from bible_music.domain.production_run import ProductionRun
from bible_music.domain.scripture import SongPassage
from bible_music.domain.take import Take

from ..views import AllowanceView, GeneratedTakeView, GenerationOfferView


def generated_take(take: Take) -> GeneratedTakeView:
    return GeneratedTakeView(take.original_audio.ref.take_id)


def generation_offer(
    run: ProductionRun | None, song: SongPassage, performances: int, maximum_cents: int
) -> GenerationOfferView:
    if run is None:
        return GenerationOfferView(performances, maximum_cents, 0, None)
    limit = run.limits.attempts_per_song
    usage = run.attempts.get(song)
    allowance = AllowanceView(limit, usage.remaining if usage else limit)
    return GenerationOfferView(
        performances, maximum_cents, run.available_cents, allowance
    )
