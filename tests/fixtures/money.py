"""Exact dollar literals for examples that aren't about storage units."""

import re

from bible_music.domain.usd import USD


def dollars(amount: str) -> USD:
    if not re.fullmatch(r"[0-9]+(?:\.[0-9]{1,9})?", amount):
        raise ValueError(f"Expected dollars with up to nine decimal places: {amount!r}")
    whole, _, fraction = amount.partition(".")
    return USD(int(whole + fraction.ljust(9, "0")))
