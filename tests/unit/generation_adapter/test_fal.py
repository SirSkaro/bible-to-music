from dataclasses import replace
from unittest.mock import Mock

import pytest

from bible_music.domain.arrangement import Arrangement, LyricPlacement
from bible_music.domain.generation_request import GenerationRequest, GeneratorIdentity
from bible_music.domain.production_run import PriceBasis, RequestPrice
from bible_music.domain.scripture import (
    PassagePlanRevision,
    ScriptureRange,
    SongPassage,
)
from bible_music.generation_adapter.fal import FalEstimate, FalPreparation, FalPricing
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
    estimate = Mock(return_value=FalEstimate("0.045000000", "0", complete=True))
    pricing = FalPricing(estimate)
    assert pricing.preview_price(request, 1) == RequestPrice(45, PriceBasis.ESTIMATE)
    estimate.assert_not_called()
    assert pricing.check_price(request, 1) == RequestPrice(45, PriceBasis.ESTIMATE)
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
    ("generation", "reads", "mills"),
    [
        ("0.045", "0.001", 46),
        ("0.000000001", "0", 1),
        ("0.044999999", "0.000000001", 45),
        ("0.045999999", "0.000000002", 47),
        ("0.000000000", "0", 0),
    ],
)
def test_round_up_once_after_including_all_required_reads(
    song_request: GenerationRequest, generation: str, reads: str, mills: int
) -> None:
    price = FalPricing(lambda _: FalEstimate(generation, reads, complete=True))
    assert price.check_price(song_request, 1) == RequestPrice(
        mills, PriceBasis.ESTIMATE
    )


@pytest.mark.parametrize(
    "evidence",
    [
        FalEstimate(None, "0", True),
        FalEstimate("0.045", None, True),
        FalEstimate("0.045", "0", False),
        FalEstimate("-0.0001", "0.001", True),
        FalEstimate("0.045", "-0.001", True),
        FalEstimate("0.0000000001", "0", True),
        FalEstimate("NaN", "0", True),
        FalEstimate("Infinity", "0", True),
        FalEstimate("n/a", "0", True),
        FalEstimate("1e99999", "0", True),
        FalEstimate("9" * 5000, "0", True),
    ],
)
def test_incomplete_or_invalid_pricing_cannot_authorize_work(
    song_request: GenerationRequest, evidence: FalEstimate
) -> None:
    assert FalPricing(lambda _: evidence).check_price(song_request, 1) is None


def test_a_price_for_one_o2_song_never_applies_to_a_different_request(
    song_request: GenerationRequest,
) -> None:
    exchange = Mock()
    pricing = FalPricing(exchange)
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
