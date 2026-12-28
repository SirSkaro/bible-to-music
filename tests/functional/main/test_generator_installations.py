"""Inspect every saved preference through the desktop's installed use cases."""

from decimal import Decimal
from itertools import combinations
from pathlib import Path
from unittest.mock import Mock, patch

import pytest

from bible_music.app.generation.queries import InspectGenerationQuery
from bible_music.app.generation.views import GenerationOfferView, OfferKind
from bible_music.app.settings.queries import InspectPreferencesQuery
from bible_music.domain.arrangement import Arrangement, LyricPlacement
from bible_music.domain.generation_request import GeneratorIdentity
from bible_music.domain.scripture import (
    PassagePlanRevision,
    ScriptureRange,
    SongPassage,
)
from bible_music.domain.usd import USD
from bible_music.main import desktop
from tests.fixtures.treatments import VERSE_ONLY

pytestmark = [pytest.mark.functional, pytest.mark.q1]

SONG = SongPassage(PassagePlanRevision("plan", "2"), ScriptureRange("edition", 7, 10))
APPROVAL = Arrangement.create(
    "3",
    SONG,
    ("Begin", "again", "today."),
    (LyricPlacement("Verse", "Lead", SONG.scripture),),
    VERSE_ONLY,
)
SPEECH = GeneratorIdentity("apple", "macOS speech")
MUREKA = GeneratorIdentity("mureka", "song", "mureka-o2")
FAL = GeneratorIdentity("fal", "song", "mureka-o2")
WAVESPEED = GeneratorIdentity("wavespeed", "song", "mureka-o2")
# Synthetic direct price and the two offline estimates with no read costs.
PRICES = {MUREKA: 100_000_000, FAL: 45_000_000, WAVESPEED: 70_000_000}
INSTALLATIONS = [
    pytest.param(
        frozenset(subset), id="+".join(g.provider for g in subset) or "offline"
    )
    for size in range(len(PRICES) + 1)
    for subset in combinations(PRICES, size)
]


def check_offer(
    offer: GenerationOfferView, preference: GeneratorIdentity, kind: OfferKind
) -> None:
    assert offer.kind == kind
    assert (offer.confirmation is not None) == (kind == OfferKind.QUOTED)
    if kind == OfferKind.FREE:
        assert offer.performances == 1 and offer.price_billionths == 0
    elif kind == OfferKind.UNAVAILABLE:
        assert offer.performances == 0 and offer.preview is None
        assert offer.price_billionths is None
    else:
        assert offer.performances == (2 if preference == MUREKA else 1)
        preview = offer.preview
        assert preview is not None
        assert (
            GeneratorIdentity(preview.provider, preview.engine, preview.model)
            == preference
        )
        assert offer.price_billionths == (
            PRICES[preference] if kind == OfferKind.QUOTED else None
        )
        if kind == OfferKind.QUOTED:
            assert offer.price_basis == (
                "maximum" if preference == MUREKA else "estimate"
            )


@pytest.mark.parametrize("installed", INSTALLATIONS)
@pytest.mark.parametrize(
    ("ceiling", "paid_offer"),
    [
        pytest.param(USD(1_000_000_000), OfferKind.QUOTED, id="all-prices-fit"),
        pytest.param(USD(44_999_999), OfferKind.INSPECTION_ONLY, id="no-price-fits"),
    ],
)
def test_offers_depend_only_on_the_preferred_service_and_ledger_ceiling(
    installed: frozenset[GeneratorIdentity],
    ceiling: USD,
    paid_offer: OfferKind,
    subtests: pytest.Subtests,
) -> None:
    mureka, fal, wavespeed = Mock(), Mock(), Mock()
    mureka.maximum.return_value = USD(PRICES[MUREKA])
    fal.reads_usd = "0"
    wavespeed.reads_usd = Decimal(0)
    with (
        patch.object(desktop, "connect"),
        patch.object(desktop, "initialize_schema"),
        patch.object(desktop, "PassagePlanner"),
        patch.object(desktop, "QtPassageGateway"),
        patch.object(desktop, "SqlitePreferences") as preferences,
        patch.object(desktop, "SqliteProductionRuns") as runs,
        patch.object(desktop, "SqliteArrangementStore") as approvals,
        patch.object(desktop, "system_keyring") as keychain,
        patch.object(desktop, "ResumeGeneration") as resume,
        patch.object(desktop, "QtArrangementGateway") as gateway,
        patch.object(desktop, "PassagesWindow") as window,
    ):
        ledger = runs.return_value
        ledger.max_ledger_amount = ceiling
        ledger.generation_snapshot.return_value = None, ()
        approvals.return_value.latest_arrangement.return_value = APPROVAL
        saved = preferences.return_value.preferred_generator
        saved.return_value = None
        desktop.create_workspace_window(
            Path("studio.sqlite"),
            mureka_service=mureka if MUREKA in installed else None,
            fal_service=fal if FAL in installed else None,
            install_wavespeed=(lambda _: wavespeed) if WAVESPEED in installed else None,
        )
        settings = window.call_args.kwargs["settings"].inspect(
            InspectPreferencesQuery()
        )
        assert {
            GeneratorIdentity(c.provider, c.engine, c.model) for c in settings.choices
        } == {SPEECH, MUREKA, *installed}
        assert set(resume.call_args.args[1]) == {SPEECH, *installed}

        inspect = gateway.call_args.args[3]
        expected = {
            SPEECH: OfferKind.FREE,
            MUREKA: OfferKind.INSPECTION_ONLY,
            FAL: OfferKind.UNAVAILABLE,
            WAVESPEED: OfferKind.UNAVAILABLE,
        }
        expected.update(dict.fromkeys(installed, paid_offer))
        for identity, kind in expected.items():
            with subtests.test(preference=identity.provider):
                saved.return_value = identity
                result = inspect(InspectGenerationQuery(SONG, APPROVAL.revision))
                check_offer(result.offer, identity, kind)

        keychain.assert_not_called()
        for service in (mureka, fal, wavespeed):
            service.session.assert_not_called()
        fal.estimate.assert_not_called()
        ledger.admit.assert_not_called()
