"""Translate complete dollar estimates into amounts the workbench can reserve."""

from fractions import Fraction

from bible_music.domain.production_run import PriceBasis, RequestPrice
from bible_music.domain.usd import USD


def usd_estimate(
    generation: Fraction | None, reads: Fraction | None
) -> RequestPrice | None:
    if generation is None or reads is None:
        return None
    billionths = 1_000_000_000 * (generation + reads)
    if not billionths.is_integer() or billionths > 2**63 - 1:
        return None
    return RequestPrice(USD(billionths.numerator), PriceBasis.ESTIMATE)
