from collections.abc import Callable
from unittest.mock import Mock

import pytest

from bible_music.app.generation.errors import RecoveryFailed
from bible_music.app.settings.commands import SupplyKeyCommand
from bible_music.app.settings.ports.inbound import SupplyKeyPort
from bible_music.app.settings.views import KeyStatusView
from bible_music.domain.generation_progress import GenerationReport
from bible_music.generation_adapter.wavespeed_http import (
    Prediction,
    WaveSpeedService,
    accepted_prediction,
    discounted_price,
)
from tests.fixtures.wavespeed_http import capture

pytestmark = [pytest.mark.unit, pytest.mark.q1]

JOB = "00000000000040008000000000000002"
COMPLETED = capture("o2-completed")["reply"]["data"]


@pytest.mark.parametrize(
    "change",
    [
        {"id": "00000000000040008000000000000001"},
        {"id": "00000000000040008000000000000003"},
        {"model": "another/model"},
        {"model": "mureka-ai/mureka-o3/generate-song"},
        {"status": "deleted"},
        {"status": "unknown"},
        {"status": "processing"},
        {"code": 1},
        {"code": -1},
        {"code": False},
        {"outputs": []},
        {"outputs": ["first.wav", "second.wav"]},
        {"outputs": [None]},
        {"outputs": None},
    ],
)
def test_an_inconclusive_reply_cannot_identify_or_retire_a_song(
    change: dict[str, object],
) -> None:
    with pytest.raises(RecoveryFailed, match="WaveSpeed"):
        Prediction.from_reply(JOB, COMPLETED | change)


@pytest.mark.parametrize("state", ["failed", "cancelled", "timeout"])
def test_provider_failure_finishes_delivery_without_financial_evidence(
    state: str,
) -> None:
    reply = COMPLETED | {"status": state, "outputs": [], "code": 500}
    assert Prediction.from_reply(JOB, reply).report == GenerationReport(None, ())


@pytest.mark.parametrize("extra", [{}, {"outputs": []}])
def test_deletion_closes_delivery_without_claiming_whether_a_song_existed(
    extra: dict[str, object],
) -> None:
    reply = {"id": JOB, "model": COMPLETED["model"], "status": "deleted"} | extra
    assert Prediction.from_reply(JOB, reply) == Prediction(
        GenerationReport(None, delivery_loss="WaveSpeed deleted the prediction.")
    )


@pytest.mark.parametrize(
    "change", [{"id": "unrelated"}, {"model": "another"}, {"outputs": None}]
)
def test_ambiguous_deletion_does_not_end_recovery(change: dict[str, object]) -> None:
    reply = {"id": JOB, "model": COMPLETED["model"], "status": "deleted"} | change
    with pytest.raises(RecoveryFailed):
        Prediction.from_reply(JOB, reply)


@pytest.mark.parametrize(
    "url",
    [
        "http://d2h7xmz5gqybh9.cloudfront.net/output/one.wav",
        "https://other.cloudfront.net/output/one.wav",
        "https://d2h7xmz5gqybh9.cloudfront.net.other.test/output/one.wav",
        "https://d2h7xmz5gqybh9.cloudfront.net@other.test/output/one.wav",
        "https://user@d2h7xmz5gqybh9.cloudfront.net/output/one.wav",
        "https://d2h7xmz5gqybh9.cloudfront.net:444/output/one.wav",
        "https://d2h7xmz5gqybh9.cloudfront.net/output/../one.wav",
        "https://d2h7xmz5gqybh9.cloudfront.net/output/a%2Fb.wav",
        "https://d2h7xmz5gqybh9.cloudfront.net/other/one.wav",
        "https://d2h7xmz5gqybh9.cloudfront.net/output/one.wav?token=private",
        "https://d2h7xmz5gqybh9.cloudfront.net/output/one.wav\r\nHeader:private",
        "https://d2h7xmz5gqybh9.cloudfront.net/output/one.mp3",
        "",
    ],
)
def test_no_untrusted_media_request_even_for_an_identified_song(url: str) -> None:
    prediction = Prediction.from_reply(JOB, COMPLETED | {"outputs": [url]})
    assert prediction.report == GenerationReport(None, (JOB,))
    assert "cloudfront" not in repr(prediction)
    connect = Mock()
    service = WaveSpeedService(connect, Mock(), None)
    with pytest.raises(RecoveryFailed, match="WAV"):
        service.download(url)
    connect.assert_not_called()


@pytest.mark.parametrize(
    "change",
    [
        {"currency": "EUR"},
        {"currency": "USD-CREDIT"},
        {"model_id": "another/route"},
        {"model_id": "mureka-ai/mureka-o3/generate-song"},
        {"discounted_price": None},
    ],
)
def test_incomplete_or_mismatched_prices_are_unusable(
    change: dict[str, object],
) -> None:
    data = capture("o2-one-wav")["reply"]["data"]
    assert discounted_price(data | change) is None


def test_the_two_song_estimate_is_already_the_whole_request_price() -> None:
    data = capture("o2-two-wavs")["reply"]["data"]
    assert discounted_price(data) == 0.14


CREATED = capture("o2-created")["reply"]["data"]
INPUTS = capture("o2-one-wav")["body"]["input"]


@pytest.mark.parametrize(
    "change",
    [
        {"model": "another/model"},
        {"model": "mureka-ai/mureka-o3/generate-song"},
        {"code": 1},
        {"code": -1},
        {"code": False},
        {"status": "unknown"},
        {"id": "../other"},
        {"id": None},
        {"id": ""},
        {"id": JOB + "?key=private"},
        {"input": {"prompt": "another song"}},
        {"input": INPUTS | {"number_of_songs": 2}},
        {"input": INPUTS | {"number_of_songs": True}},
    ],
)
def test_only_confirmation_of_the_same_request_can_identify_the_purchase(
    change: dict[str, object],
) -> None:
    with pytest.raises(RecoveryFailed):
        accepted_prediction(CREATED | change, INPUTS)


@pytest.mark.parametrize("status", ["created", "processing", "completed"])
def test_immediate_progress_preserves_the_id_and_ignores_returned_routes(
    status: str,
) -> None:
    reply = CREATED | {"status": status, "urls": {"get": "https://other.test/result"}}
    assert accepted_prediction(reply, INPUTS) == JOB


def test_a_session_requires_one_unambiguous_key_and_keeps_it_private() -> None:
    def supply(receive: Callable[[str], None]) -> SupplyKeyPort:
        def issue(command: SupplyKeyCommand) -> KeyStatusView:
            for key in keys:
                receive(key)
            return KeyStatusView(True)

        return issue

    keys = ["sensitive"]
    service = WaveSpeedService(Mock(), supply, None)
    assert "sensitive" not in repr(service.session())
    keys.append("different")
    with pytest.raises(RecoveryFailed, match="WaveSpeed key"):
        service.session()
