from io import BytesIO
from unittest.mock import Mock

import pytest

from bible_music.app.generation.errors import RecoveryFailed
from bible_music.generation_adapter.fal_http import (
    estimated_total,
    read_limited,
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


@pytest.mark.parametrize("raw", [b"abc", b"ab", b"a"])
def test_unframed_replies_fit_within_the_allowed_bytes(raw: bytes) -> None:
    response = Mock(length=None, read=BytesIO(raw).read)
    assert read_limited(response, 3) == raw


@pytest.mark.parametrize(
    ("length", "raw", "reason"),
    [
        (None, b"abcd", "limit"),
        (3, b"ab", "interrupted"),
        (4, b"", "limit"),
    ],
)
def test_both_framed_and_streamed_replies_are_bounded(
    length: int | None, raw: bytes, reason: str
) -> None:
    response = Mock(length=length, read=BytesIO(raw).read)
    with pytest.raises(RecoveryFailed, match=reason):
        read_limited(response, 3)


def test_unknown_length_cannot_cause_an_unbounded_read() -> None:
    response = Mock(length=None)
    response.read.return_value = b"abcd"
    with pytest.raises(RecoveryFailed, match="limit"):
        read_limited(response, 3)
    response.read.assert_called_once_with(4)


@pytest.mark.parametrize(
    "job",
    ["../another", "a?id=secret", "a\r\nInjected:header", "a/b", " ", "#fragment", 2],
)
def test_an_untrusted_queue_id_cannot_route_authenticated_reads(job: object) -> None:
    with pytest.raises(RecoveryFailed, match="request ID"):
        request_id(job)
