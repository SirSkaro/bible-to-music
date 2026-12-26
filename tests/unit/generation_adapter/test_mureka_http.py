from dataclasses import FrozenInstanceError
from unittest.mock import Mock

import pytest

from bible_music.app.generation.errors import RecoveryFailed
from bible_music.generation_adapter.mureka_http import MurekaService, Session, download
from tests.fixtures.mureka import Exchanges

pytestmark = [pytest.mark.unit, pytest.mark.q1]


def test_a_session_keeps_its_key_private_and_immutable() -> None:
    service = MurekaService(Mock(), Mock(), Mock())
    session = Session(service, "synthetic-credential")
    assert "synthetic-credential" not in repr(session)
    with pytest.raises(FrozenInstanceError):
        session.key = "replacement"
    with pytest.raises(FrozenInstanceError):
        service.exchange = Mock()


@pytest.mark.parametrize(
    "url",
    [
        None,
        123,
        "http://audio.invalid/wav",
        "sftp://audio.invalid/wav",
        "https:///song",
        "https://secret@audio.invalid/",
    ],
)
def test_missing_or_unsafe_original_links_make_no_request(url: object) -> None:
    traffic = Exchanges()
    with pytest.raises(RecoveryFailed, match="fresh link"):
        download(MurekaService(traffic, Mock(), Mock()), url)
    traffic.complete()


@pytest.mark.parametrize(
    ("status", "audio"),
    [(100, b"Interim"), (403, b"Expired"), (302, b"Moved"), (200, None), (200, b"")],
)
def test_interruption_and_expiration_leave_the_original_recoverable(
    status: int, audio: bytes | None
) -> None:
    traffic = Exchanges()
    url = "https://audio.invalid/first.wav?signature=synthetic"
    traffic.expect("GET", url, None, audio, status=status)
    with pytest.raises(RecoveryFailed, match="fresh link") as caught:
        download(MurekaService(traffic, Mock(), Mock()), url)
    assert "synthetic" not in str(caught.value)
    traffic.complete()


def test_a_successful_response_with_invalid_media_is_still_recoverable() -> None:
    traffic = Exchanges()
    url = "https://audio.invalid/first.wav?signature=synthetic"
    traffic.expect("GET", url, None, b"expired link", status=200)
    with pytest.raises(RecoveryFailed, match="media") as caught:
        download(MurekaService(traffic, Mock(), Mock()), url)
    assert "synthetic" not in str(caught.value)
    traffic.complete()
