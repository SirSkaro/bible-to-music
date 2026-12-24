from dataclasses import replace
from decimal import Decimal

import pytest

from bible_music.app.generation.errors import GenerationRejected
from bible_music.domain.arrangement import Arrangement, LyricPlacement, ScriptureUse
from bible_music.domain.generation_request import GenerationRequest, GeneratorIdentity
from bible_music.domain.production_run import PriceBasis, RequestPrice
from bible_music.domain.scripture import (
    PassagePlanRevision,
    ScriptureRange,
    SongPassage,
)
from bible_music.domain.usd import USD
from bible_music.generation_adapter.wavespeed import (
    WaveSpeedPreparation,
    estimate,
    song_inputs,
)
from tests.fixtures.treatments import REPEATED_CHORUS, VERSE_ONLY

pytestmark = [pytest.mark.unit, pytest.mark.q1]

SONG = SongPassage(PassagePlanRevision("plan", "2"), ScriptureRange("edition", 5, 7))
VERSE = LyricPlacement("Verse", "Lead", SONG.scripture)
APPROVAL = Arrangement.create("4", SONG, ("Hear", "me!"), (VERSE,), VERSE_ONLY)


def test_one_wavespeed_wav_keeps_the_prompt_and_leaves_the_vocal_open() -> None:
    prompt = "  Warm alto, electro swing.\n "
    approval = replace(APPROVAL, treatment=replace(VERSE_ONLY, prompt=prompt))
    preparation = WaveSpeedPreparation()
    identity = GeneratorIdentity("wavespeed", "song", "mureka-o2")
    assert preparation.identity() == identity
    assert preparation.performance_count() == 1
    assert preparation.prepare(approval) == GenerationRequest(
        approval.revision,
        identity,
        "[Verse]\nHear me!",
        prompt,
        "WAV · No separate vocal preference",
    )


def test_limit_counts_section_markers_breaks_and_authorized_repeats() -> None:
    chorus = LyricPlacement("Chorus", "Lead", ScriptureRange("edition", 5, 6))
    verse = LyricPlacement("Verse", "Lead", ScriptureRange("edition", 6, 7))
    words = "é" * 2966
    approval = Arrangement.create(
        "5",
        SONG,
        ("Go", words),
        (chorus, verse, replace(chorus, origin=ScriptureUse.REPEAT)),
        REPEATED_CHORUS,
    )
    generator = WaveSpeedPreparation()
    request = generator.prepare(approval)
    assert request.lyrics == f"[Chorus]\nGo\n\n[Verse]\n{words}\n\n[Chorus]\nGo"
    assert len(request.lyrics) == 3000
    longer = replace(approval.lyrics, scripture_words=("Go", words + "!"))
    with pytest.raises(GenerationRejected, match=r"lyrics.*3001.*3000"):
        generator.prepare(replace(approval, lyrics=longer))


def test_prompt_limit_includes_whitespace_without_truncation() -> None:
    prompt = " " + "É" * 1022 + "\n"
    preparation = WaveSpeedPreparation()
    treatment = replace(VERSE_ONLY, prompt=prompt)
    assert preparation.prepare(replace(APPROVAL, treatment=treatment)).prompt == prompt
    with pytest.raises(GenerationRejected, match=r"prompt.*1025.*1024"):
        preparation.prepare(
            replace(APPROVAL, treatment=replace(treatment, prompt=prompt + " "))
        )


@pytest.mark.parametrize(
    ("change", "count"),
    [
        ({"generator": GeneratorIdentity("fal", "song", "mureka-o2")}, 1),
        ({"generator": GeneratorIdentity("wavespeed", "song", "another")}, 1),
        ({"lead_vocal": "female"}, 1),
        ({"prompt": None}, 1),
        ({"lyrics": "é" * 3001}, 1),
        ({"prompt": "é" * 1025}, 1),
        ({}, 0),
        ({}, 2),
    ],
)
def test_an_unsupported_direction_cannot_be_priced_or_silently_dropped(
    change: dict[str, object],
    count: int,
) -> None:
    request = replace(WaveSpeedPreparation().prepare(APPROVAL), **change)
    assert song_inputs(request, count) is None


@pytest.mark.parametrize(
    ("amount", "reads", "billionths"),
    [
        (0, Decimal(0), 0),
        (Decimal("0.07"), Decimal("0.001"), 71_000_000),
        (Decimal("0.069999"), Decimal("0.000001"), 70_000_000),
        (Decimal("0.069999"), Decimal("0.000002"), 70_001_000),
        (Decimal("0.000000001"), Decimal(0), 1),
        (1, Decimal(0), 1_000_000_000),
        (Decimal("1e9"), Decimal(0), 1_000_000_000_000_000_000),
    ],
)
def test_include_required_reads_in_the_exact_estimate(
    amount: Decimal | int, reads: Decimal, billionths: int
) -> None:
    assert estimate(amount, reads) == RequestPrice(USD(billionths), PriceBasis.ESTIMATE)


@pytest.mark.parametrize(
    "amount",
    [
        None,
        True,
        "0.07",
        -1,
        Decimal("-0.000001"),
        Decimal("NaN"),
        Decimal("Infinity"),
        Decimal("1e-10"),
        Decimal("1e90"),
        Decimal("1e15"),
    ],
)
def test_unknown_or_invalid_components_cannot_establish_a_price(amount: object) -> None:
    assert estimate(amount, Decimal("0.01")) is None
    assert estimate(Decimal("0.07"), amount) is None


def test_the_same_rendered_limits_apply_to_the_serialized_request() -> None:
    request = replace(
        WaveSpeedPreparation().prepare(APPROVAL),
        generator=GeneratorIdentity("wavespeed", "song", "mureka-o2"),
        lyrics="é" * 3000,
        prompt="é" * 1024,
    )
    assert song_inputs(request, 1) == {
        "lyrics": "é" * 3000,
        "prompt": "é" * 1024,
        "number_of_songs": 1,
        "output_format": "wav",
    }


def test_the_complete_reservation_must_fit_the_ledger() -> None:
    highest = Decimal("9223372036.854775807")
    assert estimate(highest, 0) == RequestPrice(
        USD(9_223_372_036_854_775_807), PriceBasis.ESTIMATE
    )
    assert estimate(highest, Decimal("0.000000001")) is None


def test_two_unsupported_price_components_cannot_mask_each_other() -> None:
    assert estimate(Decimal("0.0700000001"), Decimal("0.0000000009")) is None
