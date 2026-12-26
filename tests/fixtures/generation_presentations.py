"""Recorded generation results for desktop presentation examples."""

from bible_music.desktop_adapter.generation_presenter import (
    GenerationResult,
    RequestPreview,
)

PREVIEW = RequestPreview(
    arrangement_id="fifth",
    revision="3",
    provider="studio",
    engine="song",
    model=None,
    settings="Solo",
    prompt=None,
    lyrics="Request lyrics",
)


def completed_generation(takes: tuple[str, ...], count: int = 1) -> GenerationResult:
    return GenerationResult(
        run_id="run",
        operation_id="operation",
        arrangement_id="original",
        revision="3",
        performances=count,
        status="SETTLED",
        held_billionths=0,
        charge_billionths=1_750_000_000,
        awaiting_results=False,
        pending=0,
        take_ids=takes,
        failures=(),
        outstanding=False,
        calculated_billionths=0,
        price_billionths=3_000_000_000,
        price_basis="maximum",
    )
