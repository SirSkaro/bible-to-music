"""Prepare one fal O2 song and price the same input sent to the queue."""

from collections.abc import Callable
from fractions import Fraction
from re import fullmatch

from bible_music.app.generation.ports.outbound import VocalArtist
from bible_music.domain.arrangement import Arrangement
from bible_music.domain.generation_request import GenerationRequest, GeneratorIdentity
from bible_music.domain.production_run import RequestPrice

from .o2 import render_lyrics, vocal_preference
from .pricing import usd_estimate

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
    def __init__(
        self, estimate: Callable[[dict[str, str]], str | None], reads_usd: str | None
    ) -> None:
        self._estimate = estimate
        self._reads = _dollars(reads_usd)

    def identity(self) -> GeneratorIdentity:
        return FAL_O2

    def preview_price(
        self, request: GenerationRequest, performances: int
    ) -> RequestPrice | None:
        if song_inputs(request, performances) is None:
            return None
        return usd_estimate(_dollars("0.045"), self._reads)

    def check_price(
        self, request: GenerationRequest, performances: int
    ) -> RequestPrice | None:
        inputs = song_inputs(request, performances)
        if inputs is None or self._reads is None:
            return None
        return usd_estimate(_dollars(self._estimate(inputs)), self._reads)
