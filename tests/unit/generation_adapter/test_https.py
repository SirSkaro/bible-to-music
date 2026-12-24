from io import BytesIO
from unittest.mock import Mock

import pytest

from bible_music.app.generation.errors import RecoveryFailed
from bible_music.generation_adapter.https import read_limited

pytestmark = [pytest.mark.unit, pytest.mark.q1]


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
