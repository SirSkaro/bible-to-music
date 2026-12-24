"""One O2 WAV through WaveSpeed, without a separate vocal preference."""

from decimal import Decimal
from fractions import Fraction
from math import ceil

from bible_music.domain.arrangement import Arrangement
from bible_music.domain.generation_request import GenerationRequest, GeneratorIdentity
from bible_music.domain.production_run import PriceBasis, RequestPrice

from .o2 import render_lyrics

LYRIC_LIMIT = 3000
PROMPT_LIMIT = 1024
WAVESPEED_O2 = GeneratorIdentity("wavespeed", "song", "mureka-o2")


class WaveSpeedPreparation:
    def identity(self) -> GeneratorIdentity:
        return WAVESPEED_O2

    def performance_count(self) -> int:
        return 1

    def prepare(self, approval: Arrangement) -> GenerationRequest:
        return GenerationRequest(
            approval.revision,
            WAVESPEED_O2,
            render_lyrics(approval, lyric_limit=LYRIC_LIMIT, prompt_limit=PROMPT_LIMIT),
            approval.treatment.prompt,
            "WAV · No separate vocal preference",
        )


def song_inputs(
    request: GenerationRequest, performances: int
) -> dict[str, object] | None:
    if (
        request.generator != WAVESPEED_O2
        or performances != 1
        or request.lead_vocal is not None
        or request.prompt is None
        or len(request.prompt) > PROMPT_LIMIT
        or len(request.lyrics) > LYRIC_LIMIT
    ):
        return None
    return {
        "lyrics": request.lyrics,
        "prompt": request.prompt,
        "number_of_songs": performances,
        "output_format": "wav",
    }


def _dollars(value: object) -> Fraction | None:
    # JSON prices are numbers. Bound exponents before converting scientific notation.
    if type(value) is int:
        value = Decimal(value)
    if not isinstance(value, Decimal) or not value.is_finite() or value < 0:
        return None
    if -9 <= value.as_tuple().exponent <= 15:
        return Fraction(value)
    return None


def estimate(generation: object, reads: object) -> RequestPrice | None:
    price = _dollars(generation)
    required = _dollars(reads)
    if price is None or required is None:
        return None
    mills = ceil((price + required) * 1000)
    if mills > 2**63 - 1:
        return None
    return RequestPrice(mills, PriceBasis.ESTIMATE)
