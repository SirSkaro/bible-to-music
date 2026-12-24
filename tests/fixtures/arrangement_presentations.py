"""Recorded responses at the arrangement presenter's gateway."""

from bible_music.desktop_adapter.arrangement_presenter import (
    Arrangement,
    Brief,
    Direction,
    GenerationResult,
    Placement,
)

DELEGATED_BRIEF = Brief(
    Direction("Delegated"),
    Direction("Delegated"),
    Direction("Delegated"),
    "Balanced",
    "",
)

JAZZ_CHORUS = Arrangement(
    "fifth",
    "3",
    "Single terminal chorus",
    "Jazz",
    "  Genre: Jazz\nQuiet.  ",
    (
        Placement("Verse", "Lead", "We sing", "Scripture", 4, 6),
        Placement("Chorus", "All", "with joy.", "Scripture", 6, 8),
    ),
    Brief(
        Direction("Fixed", "Single terminal chorus"),
        Direction("Guided", "Try EDM"),
        Direction("Fixed", "  Genre: Jazz\nQuiet.  "),
        "Wide",
        "",
    ),
)

SHARED_REFRAIN = Arrangement(
    "sixth",
    "1",
    "Shared custom refrain",
    "Acoustic folk",
    "  Begin\u00a0softly.\n\nBuild.  ",
    (
        Placement("Verse", "Lead", "We sing with joy.", "Scripture", 4, 8),
        Placement(
            "Refrain", "All", "Remember, remember!", "Custom refrain", None, None
        ),
    ),
    Brief(
        Direction("Guided", "Use the shared refrain"),
        Direction("Guided", "Acoustic"),
        Direction("Fixed", "  Begin\u00a0softly.\n\nBuild.  "),
        "Wide",
        "Remember, remember!",
    ),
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
