"""Sanitized WaveSpeed exchanges from docs/wavespeed-o2-research.md."""

import json
from pathlib import Path

from .https import HttpsExchanges

CAPTURES = Path(__file__).parent / "replays/wavespeed"


def capture(name: str) -> dict[str, object]:
    return json.loads((CAPTURES / f"{name}.json").read_text(encoding="utf-8"))


class WaveSpeedExchanges(HttpsExchanges):
    def replay(self, name: str, *, key: str = "test-key", **changes: object) -> None:
        self.expect(**(capture(name) | changes), authorization=f"Bearer {key}")
