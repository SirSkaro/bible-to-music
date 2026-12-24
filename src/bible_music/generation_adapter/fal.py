"""Prepare one fal O2 song and price the same input sent to the queue."""

from collections.abc import Callable
from dataclasses import dataclass
from fractions import Fraction
from math import ceil
from re import fullmatch

from bible_music.app.generation.ports.outbound import VocalArtist
from bible_music.domain.arrangement import Arrangement
from bible_music.domain.generation_request import GenerationRequest, GeneratorIdentity
from bible_music.domain.production_run import PriceBasis, RequestPrice

from .o2 import render_lyrics, vocal_preference

FAL_O2 = GeneratorIdentity("fal", "song", "mureka-o2")


class FalPreparation:
    def __init__(self, artist: VocalArtist) -> None:
        self._artist = artist

    def identity(self) -> GeneratorIdentity:
        return FAL_O2

    def performance_count(self) -> int:
        return 1

    def prepare(self, approval: Arrangement) -> GenerationRequest:
        lyrics = render_lyrics(approval, lyric_limit=5000, prompt_limit=1024)
        vocal = vocal_preference(approval, self._artist)
        return GenerationRequest(
            approval.revision,
            FAL_O2,
            lyrics,
            approval.treatment.prompt,
            f"Vocal preference · {vocal} · WAV",
            lead_vocal=vocal,
        )


@dataclass(frozen=True)
class FalEstimate:
    """Interpreted pricing evidence, including all required reads for this job."""

    generation_usd: str | None
    reads_usd: str | None
    complete: bool


def song_inputs(request: GenerationRequest, performances: int) -> dict[str, str] | None:
    if request.generator != FAL_O2 or performances != 1:
        return None
    if request.prompt is None or request.lead_vocal is None:
        return None
    return {
        "model": "mureka-o2",
        "lyrics": request.lyrics,
        "prompt": request.prompt,
        "gender": request.lead_vocal,
        "output_format": "wav",
    }


def _dollars(amount: str | None) -> Fraction | None:
    if isinstance(amount, str) and fullmatch(r"[0-9]+(?:\.[0-9]{1,9})?", amount):
        try:
            return Fraction(amount)
        except ValueError:  # A decimal string can exceed the integer conversion limit.
            return None
    return None


class FalPricing:
    def __init__(self, estimate: Callable[[dict[str, str]], FalEstimate]) -> None:
        self._estimate = estimate

    def identity(self) -> GeneratorIdentity:
        return FAL_O2

    def preview_price(
        self, request: GenerationRequest, performances: int
    ) -> RequestPrice | None:
        if song_inputs(request, performances) is None:
            return None
        return RequestPrice(45, PriceBasis.ESTIMATE)

    def check_price(
        self, request: GenerationRequest, performances: int
    ) -> RequestPrice | None:
        inputs = song_inputs(request, performances)
        if inputs is None:
            return None
        estimate = self._estimate(inputs)
        generation = _dollars(estimate.generation_usd)
        reads = _dollars(estimate.reads_usd)
        if not estimate.complete or generation is None or reads is None:
            return None
        return RequestPrice(ceil((generation + reads) * 1000), PriceBasis.ESTIMATE)
