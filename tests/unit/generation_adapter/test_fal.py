from dataclasses import replace
from unittest.mock import Mock

import pytest

from bible_music.app.generation.errors import GenerationRejected
from bible_music.domain.arrangement import Arrangement, LyricPlacement
from bible_music.domain.generation_request import GenerationRequest, GeneratorIdentity
from bible_music.domain.production_run import PriceBasis, RequestPrice
from bible_music.domain.scripture import (
    PassagePlanRevision,
    ScriptureRange,
    SongPassage,
)
from bible_music.domain.usd import USD
from bible_music.generation_adapter.fal import FalPreparation, FalPricing
from tests.fixtures.treatments import VERSE_ONLY

pytestmark = [pytest.mark.unit, pytest.mark.q1]

SONG = SongPassage(PassagePlanRevision("plan", "2"), ScriptureRange("edition", 5, 7))
APPROVAL = Arrangement.create(
    "4",
    SONG,
    ("Hear", "me!"),
    (LyricPlacement("Verse", "Lead", SONG.scripture),),
    VERSE_ONLY,
)


def test_one_fal_song_has_a_local_price_and_an_explicit_check_for_the_same_wav() -> (
    None
):
    artist = Mock()
    artist.lead_vocal.return_value = "male"
    preparation = FalPreparation(artist)
    request = preparation.prepare(APPROVAL)
    assert (
        request.generator
        == preparation.identity()
        == GeneratorIdentity("fal", "song", "mureka-o2")
    )
    assert preparation.performance_count() == 1
    assert request.settings == "Vocal preference · male · WAV"
    estimate = Mock(return_value="0.045000000")
    pricing = FalPricing(estimate, reads_usd="0")
    assert pricing.preview_price(request, 1) == RequestPrice(
        USD(45_000_000), PriceBasis.ESTIMATE
    )
    estimate.assert_not_called()
    assert pricing.check_price(request, 1) == RequestPrice(
        USD(45_000_000), PriceBasis.ESTIMATE
    )
    estimate.assert_called_once_with(
        {
            "model": "mureka-o2",
            "lyrics": "[Verse]\nHear me!",
            "prompt": VERSE_ONLY.prompt,
            "gender": "male",
            "output_format": "wav",
        }
    )


@pytest.fixture
def song_request() -> GenerationRequest:
    artist = Mock()
    artist.lead_vocal.return_value = "female"
    return FalPreparation(artist).prepare(APPROVAL)


@pytest.mark.parametrize(
    ("generation", "reads", "billionths"),
    [
        ("0.045", "0.001", 46_000_000),
        ("0.000000001", "0", 1),
        ("0.044999999", "0.000000001", 45_000_000),
        ("0.045999999", "0.000000002", 46_000_001),
        ("9223372036.854775807", "0.000000001", 9_223_372_036_854_775_808),
        ("0.000000000", "0", 0),
    ],
)
def test_include_required_reads_in_the_exact_estimate(
    song_request: GenerationRequest, generation: str, reads: str, billionths: int
) -> None:
    price = FalPricing(lambda _: generation, reads_usd=reads)
    assert price.check_price(song_request, 1) == RequestPrice(
        USD(billionths), PriceBasis.ESTIMATE
    )


@pytest.mark.parametrize(
    ("generation", "reads"),
    [
        (None, "0"),
        ("0.045", None),
        ("-0.0001", "0.001"),
        ("0.045", "-0.001"),
        ("0.0000000001", "0"),
        ("NaN", "0"),
        ("Infinity", "0"),
        ("n/a", "0"),
        ("1e99999", "0"),
        ("9" * 5000, "0"),
    ],
)
def test_incomplete_or_invalid_pricing_cannot_authorize_work(
    song_request: GenerationRequest, generation: str | None, reads: str | None
) -> None:
    assert FalPricing(lambda _: generation, reads).check_price(song_request, 1) is None


def test_a_price_for_one_o2_song_never_applies_to_a_different_request(
    song_request: GenerationRequest,
) -> None:
    exchange = Mock()
    pricing = FalPricing(exchange, reads_usd="0")
    assert pricing.identity() == song_request.generator
    for request, count in (
        (song_request, 2),
        (song_request, 0),
        (
            replace(
                song_request, generator=GeneratorIdentity("mureka", "song", "mureka-o2")
            ),
            1,
        ),
        (replace(song_request, generator=GeneratorIdentity("fal", "song", "other")), 1),
        (replace(song_request, prompt=None), 1),
        (replace(song_request, lead_vocal=None), 1),
    ):
        assert pricing.preview_price(request, count) is None
        assert pricing.check_price(request, count) is None
    exchange.assert_not_called()


def test_fal_prices_the_full_input_up_to_its_own_rendered_limits() -> None:
    artist = Mock()
    artist.lead_vocal.return_value = "female"
    fal = FalPreparation(artist)
    prompt = "É" * 1024
    word = "a" * 4989
    approval = replace(
        APPROVAL,
        treatment=replace(VERSE_ONLY, prompt=prompt),
        lyrics=replace(APPROVAL.lyrics, scripture_words=("Go", word)),
    )
    request = fal.prepare(approval)
    assert request.prompt == prompt
    assert request.lyrics == f"[Verse]\nGo {word}"
    with pytest.raises(GenerationRejected, match=r"lyrics.*5001.*5000"):
        fal.prepare(
            replace(
                approval,
                lyrics=replace(approval.lyrics, scripture_words=("Go", word + "!")),
            )
        )
    with pytest.raises(GenerationRejected, match=r"prompt.*1025.*1024"):
        fal.prepare(
            replace(approval, treatment=replace(VERSE_ONLY, prompt=prompt + " "))
        )


def test_unknown_read_costs_block_even_the_local_offer(
    song_request: GenerationRequest,
) -> None:
    exchange = Mock()
    pricing = FalPricing(exchange, reads_usd=None)
    assert pricing.preview_price(song_request, 1) is None
    assert pricing.check_price(song_request, 1) is None
    exchange.assert_not_called()
