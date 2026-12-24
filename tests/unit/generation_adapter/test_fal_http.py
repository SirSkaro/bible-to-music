import pytest

from bible_music.app.generation.errors import RecoveryFailed
from bible_music.generation_adapter.fal_http import (
    estimated_total,
    request_id,
)

pytestmark = [pytest.mark.unit, pytest.mark.q1]

ITEM = {
    "endpoint_id": "mureka/api/generate/song",
    "count": 1,
    "basis": "input",
    "status": "complete",
    "cost_total": "0.045000000",
}
ESTIMATE = {
    "currency": "USD",
    "pricing": "account",
    "status": "complete",
    "cost_total": "0.045000000",
    "items": [ITEM],
}


@pytest.mark.parametrize(
    "change",
    [
        {"currency": "EUR"},
        {"pricing": "public"},
        {"status": "partial"},
        {"items": []},
        {"items": [ITEM, ITEM]},
        {"items": [None]},
        {"items": [ITEM | {"endpoint_id": "other"}]},
        {"items": [ITEM | {"count": 2}]},
        {"items": [ITEM | {"count": 0}]},
        {"items": [ITEM | {"count": True}]},
        {"items": [ITEM | {"basis": "historical"}]},
        {"items": [ITEM | {"status": "unavailable"}]},
        {"items": [ITEM | {"error": {"type": "not_supported"}}]},
        {"cost_total": "0.044"},
        {"cost_total": "0.046"},
        {"cost_total": None},
        {"cost_total": 123, "items": [ITEM | {"cost_total": 123}]},
    ],
)
def test_only_complete_matching_account_totals_can_price_an_o2_song(
    change: dict[str, object],
) -> None:
    assert estimated_total(ESTIMATE | change) is None


@pytest.mark.parametrize(
    "job",
    ["../another", "a?id=secret", "a\r\nInjected:header", "a/b", " ", "#fragment", 2],
)
def test_an_untrusted_queue_id_cannot_route_authenticated_reads(job: object) -> None:
    with pytest.raises(RecoveryFailed, match="request ID"):
        request_id(job)
