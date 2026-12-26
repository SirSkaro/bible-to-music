import json
from dataclasses import replace
from decimal import Decimal
from functools import partial
from pathlib import Path
from unittest.mock import Mock

import pytest

from bible_music.app.generation.errors import GenerationRejected, RecoveryFailed
from bible_music.app.settings.credentials import SupplyKey
from bible_music.app.settings.errors import CredentialUnavailable
from bible_music.domain.arrangement import ArrangementRevision
from bible_music.domain.generation_progress import GenerationProgress, GenerationReport
from bible_music.domain.generation_request import GenerationRequest, GeneratorIdentity
from bible_music.domain.production_run import (
    Evidence,
    Generation,
    GenerationQuote,
    PaidOperation,
    PriceBasis,
    RequestPrice,
    Reservation,
    Status,
)
from bible_music.domain.scripture import (
    PassagePlanRevision,
    ScriptureRange,
    SongPassage,
)
from bible_music.domain.usd import USD
from bible_music.generation_adapter.wavespeed_generation import (
    WaveSpeedRecovery,
    WaveSpeedSubmission,
)
from bible_music.generation_adapter.wavespeed_http import WaveSpeedService
from tests.fixtures.wavespeed_http import WaveSpeedExchanges, capture

pytestmark = [pytest.mark.component, pytest.mark.q1]

REQUEST = GenerationRequest(
    ArrangementRevision("music", "3"),
    GeneratorIdentity("wavespeed", "song", "mureka-o2"),
    "[Verse]\nThe dawn lights the valley",
    "Bright acoustic folk",
    "WAV · No separate vocal preference",
)
PRICE = RequestPrice(USD(70_000_000), PriceBasis.ESTIMATE)


def test_inspection_is_local_and_only_authorization_discloses_the_song_for_pricing() -> (
    None
):
    traffic = WaveSpeedExchanges()
    keys = Mock()
    keys.read_key.return_value = "test-key"
    service = WaveSpeedService(
        traffic, partial(SupplyKey, keys, "wavespeed"), reads_usd=Decimal(0)
    )
    authority = Mock()
    submission = WaveSpeedSubmission(service, authority)
    assert submission.identity() == REQUEST.generator
    assert submission.preview_price(REQUEST, 1) == PRICE
    keys.read_key.assert_not_called()
    traffic.replay("o2-one-wav")
    assert submission.check_price(REQUEST, 1) == PRICE
    keys.read_key.assert_called_once_with("wavespeed")
    authority.begin_submission.assert_not_called()
    traffic.complete()


def service_for(traffic: WaveSpeedExchanges, key: str = "test-key") -> WaveSpeedService:
    keys = Mock()
    keys.read_key.return_value = key
    return WaveSpeedService(
        traffic, partial(SupplyKey, keys, "wavespeed"), reads_usd=Decimal(0)
    )


def test_a_second_choice_has_no_offer_even_if_the_service_can_price_two() -> None:
    traffic = WaveSpeedExchanges()
    generator = WaveSpeedSubmission(service_for(traffic), Mock())
    assert generator.preview_price(REQUEST, 2) is None
    assert generator.check_price(REQUEST, 2) is None
    traffic.complete()


def test_changed_discount_is_an_estimate_even_if_the_payable_total_is_zero() -> None:
    traffic = WaveSpeedExchanges()
    generator = WaveSpeedSubmission(service_for(traffic), Mock())
    for price, billionths in [(0.035, 35_000_000), (0, 0), (0.070001, 70_001_000)]:
        traffic.replay(
            "o2-one-wav", reply=reply_with("o2-one-wav", discounted_price=price)
        )
        assert generator.check_price(REQUEST, 1) == RequestPrice(
            USD(billionths), PriceBasis.ESTIMATE
        )
    traffic.complete()


def reply_with(name: str, **changes: object) -> dict[str, object]:
    reply = capture(name)["reply"]
    reply["data"].update(changes)
    return reply


@pytest.mark.parametrize(
    "changes",
    [
        {"status": 307},
        {"status": 403},
        {"reply": b"not json"},
        {"reply": TimeoutError("private")},
        {"reply": {"code": 403, "data": reply_with("o2-one-wav")["data"]}},
    ],
)
def test_inconclusive_pricing_stops_without_a_retry_or_list_price(
    changes: dict[str, object],
) -> None:
    traffic = WaveSpeedExchanges()
    traffic.replay("o2-one-wav", **changes)
    assert (
        WaveSpeedSubmission(service_for(traffic), Mock()).check_price(REQUEST, 1)
        is None
    )
    traffic.complete()


@pytest.mark.parametrize("key", ["", "bad\r\nkey", "Ü"])
def test_missing_or_unsafe_keys_stop_before_disclosing_the_song(key: str) -> None:
    traffic = WaveSpeedExchanges()
    assert (
        WaveSpeedSubmission(service_for(traffic, key), Mock()).check_price(REQUEST, 1)
        is None
    )
    traffic.complete()


SONG = SongPassage(PassagePlanRevision("plan", "1"), ScriptureRange("edition", 5, 10))
QUOTE = GenerationQuote(REQUEST, Generation(SONG, 1), PRICE)
PREDICTION = "00000000000040008000000000000002"
RECORDING = Path(__file__).parents[2] / "fixtures/replays/repeated-chorus/take.wav"
MEDIA = "https://d2h7xmz5gqybh9.cloudfront.net/output/000000000000-00000000-0000-4000-8000-000000000003.wav"
ACCEPTED = Evidence(Status.ACCEPTED, PREDICTION)


def test_the_exact_admission_precedes_the_one_post_and_returns_the_prediction() -> None:
    traffic = WaveSpeedExchanges()
    authority = Mock()
    traffic.replay(
        "o2-created",
        before_reply=lambda: authority.begin_submission.assert_called_once_with(
            "run", "op", QUOTE
        ),
    )
    submission = WaveSpeedSubmission(service_for(traffic), authority)
    assert submission.submit_quoted("run", "op", QUOTE) == (
        GenerationReport(ACCEPTED),
        (),
    )
    traffic.complete()


def test_a_second_submission_during_the_post_cannot_buy_another_performance() -> None:
    traffic = WaveSpeedExchanges()
    authority = Mock()
    authority.begin_submission.side_effect = [None, ValueError("Already submitted")]
    submission = WaveSpeedSubmission(service_for(traffic), authority)

    def compete_for_the_same_operation() -> None:
        with pytest.raises(ValueError, match="Already submitted"):
            submission.submit_quoted("run", "op", QUOTE)

    traffic.replay("o2-created", before_reply=compete_for_the_same_operation)
    report, _ = submission.submit_quoted("run", "op", QUOTE)
    assert report == GenerationReport(ACCEPTED)
    traffic.complete()


@pytest.mark.parametrize(
    "changes",
    [
        {"reply": TimeoutError("secret")},
        {"status": 307},
        {"status": 403},
        {"reply": reply_with("o2-created", model="another/model")},
    ],
)
def test_unconfirmed_submission_keeps_the_original_hold(
    changes: dict[str, object],
) -> None:
    traffic = WaveSpeedExchanges()
    authority = Mock()
    traffic.replay("o2-created", **changes)
    submission = WaveSpeedSubmission(service_for(traffic), authority)
    assert submission.submit_quoted("run", "op", QUOTE) == (
        GenerationReport(Evidence(Status.UNCERTAIN)),
        (),
    )
    authority.begin_submission.assert_called_once_with("run", "op", QUOTE)
    traffic.complete()


@pytest.mark.parametrize(
    "quote",
    [
        replace(QUOTE, price=RequestPrice(USD(70_000_000))),
        replace(QUOTE, work=Generation(SONG, 2)),
        replace(QUOTE, request=replace(REQUEST, lead_vocal="male")),
    ],
)
def test_only_an_estimate_for_one_supported_song_can_consume_authority(
    quote: GenerationQuote,
) -> None:
    traffic = WaveSpeedExchanges()
    authority = Mock()
    with pytest.raises(GenerationRejected, match="estimate"):
        WaveSpeedSubmission(service_for(traffic), authority).submit_quoted(
            "run", "op", quote
        )
    authority.begin_submission.assert_not_called()
    traffic.complete()


def test_inaccessible_key_rejects_before_consuming_submission_authority() -> None:
    traffic = WaveSpeedExchanges()
    keys = Mock()
    keys.read_key.side_effect = CredentialUnavailable("private")
    service = replace(
        service_for(traffic), supply=partial(SupplyKey, keys, "wavespeed")
    )
    authority = Mock()
    with pytest.raises(GenerationRejected, match="WaveSpeed key") as failure:
        WaveSpeedSubmission(service, authority).submit_quoted("run", "op", QUOTE)
    assert "private" not in str(failure.value)
    authority.begin_submission.assert_not_called()
    traffic.complete()


def test_an_already_consumed_admission_cannot_reach_the_provider() -> None:
    traffic = WaveSpeedExchanges()
    authority = Mock()
    authority.begin_submission.side_effect = ValueError("Already submitted")
    with pytest.raises(ValueError, match="Already submitted"):
        WaveSpeedSubmission(service_for(traffic), authority).submit_quoted(
            "run", "op", QUOTE
        )
    traffic.complete()


def progress(evidence: Evidence = ACCEPTED) -> GenerationProgress:
    operation = PaidOperation(Reservation("op", PRICE, QUOTE.work), evidence)
    return GenerationProgress("run", REQUEST, operation)


def test_resume_checks_the_original_once_with_the_current_key_while_processing() -> (
    None
):
    traffic = WaveSpeedExchanges()
    traffic.replay("o2-processing", key="replacement")
    recovery = WaveSpeedRecovery(service_for(traffic, "replacement"))
    assert recovery.identity() == REQUEST.generator
    assert recovery.reconcile(progress()) == GenerationReport(None)
    traffic.complete()


def test_no_speculative_lookup_for_a_lost_reply_or_already_finished_work() -> None:
    traffic = WaveSpeedExchanges()
    supply = Mock()
    recovery = WaveSpeedRecovery(replace(service_for(traffic), supply=supply))
    with pytest.raises(RecoveryFailed, match="prediction ID"):
        recovery.reconcile(progress(Evidence(Status.UNCERTAIN)))
    finished = progress().advance(GenerationReport(None, ()))
    assert recovery.reconcile(finished) == GenerationReport(None)
    supply.assert_not_called()
    traffic.complete()


def test_a_missing_prediction_never_proves_rejection() -> None:
    traffic = WaveSpeedExchanges()
    traffic.replay("missing-prediction")
    missing = progress(
        Evidence(Status.ACCEPTED, "00000000-0000-4000-8000-000000000001")
    )
    with pytest.raises(RecoveryFailed, match="WaveSpeed"):
        WaveSpeedRecovery(service_for(traffic)).reconcile(missing)
    traffic.complete()


def test_the_prediction_identifies_one_result_before_its_credential_free_download() -> (
    None
):
    traffic = WaveSpeedExchanges()
    traffic.replay("o2-completed")
    recovery = WaveSpeedRecovery(service_for(traffic))
    report = recovery.reconcile(progress())
    assert report == GenerationReport(None, (PREDICTION,))
    known = progress().advance(report)
    assert known.operation.calculated == USD(70_000_000)
    audio = RECORDING.read_bytes()
    traffic.expect("GET", MEDIA, audio)
    assert recovery.retrieve(known, PREDICTION) == audio
    traffic.complete()


def test_a_later_failure_cannot_erase_an_identified_result() -> None:
    traffic = WaveSpeedExchanges()
    traffic.replay("o2-processing", reply=reply_with("o2-processing", status="failed"))
    known = progress().advance(GenerationReport(None, (PREDICTION,)))
    with pytest.raises(RecoveryFailed, match="conflict"):
        WaveSpeedRecovery(service_for(traffic)).reconcile(known)
    traffic.complete()


def test_a_temporary_link_only_serves_the_pending_result_and_its_original_operation() -> (
    None
):
    traffic = WaveSpeedExchanges()
    traffic.replay("o2-completed")
    recovery = WaveSpeedRecovery(service_for(traffic))
    known = progress().advance(recovery.reconcile(progress()))
    with pytest.raises(RecoveryFailed, match="pending"):
        recovery.retrieve(known, "other")
    with pytest.raises(RecoveryFailed, match="original"):
        recovery.retrieve(replace(known, run_id="different"), PREDICTION)
    traffic.complete()


def test_an_interrupted_download_can_resume_from_a_new_link_without_a_receipt() -> None:
    traffic = WaveSpeedExchanges()
    traffic.replay("o2-completed")
    recovery = WaveSpeedRecovery(service_for(traffic))
    pending = progress().advance(recovery.reconcile(progress()))
    traffic.expect("GET", MEDIA, b"RIFF", declared_length=512)
    with pytest.raises(RecoveryFailed, match="interrupted"):
        recovery.retrieve(pending, PREDICTION)
    refreshed = MEDIA.rsplit("/", 1)[0] + "/another-delivery.wav"
    traffic.replay(
        "o2-completed", reply=reply_with("o2-completed", outputs=[refreshed])
    )
    audio = RECORDING.read_bytes()
    traffic.expect("GET", refreshed, audio)
    assert (
        WaveSpeedRecovery(service_for(traffic)).retrieve(pending, PREDICTION) == audio
    )
    traffic.complete()


@pytest.mark.parametrize(
    ("status", "body"),
    [
        (200, b"ID3not-wav"),
        (200, RECORDING.read_bytes()[:-1]),
        (307, RECORDING.read_bytes()),
        (403, b"expired"),
        (200, TimeoutError("private")),
    ],
    ids=["lossy", "truncated", "redirect", "expired", "interrupted"],
)
def test_no_incomplete_or_failed_response_becomes_a_take(
    status: int, body: object
) -> None:
    traffic = WaveSpeedExchanges()
    traffic.replay("o2-completed")
    traffic.expect("GET", MEDIA, body, status=status)
    pending = progress().advance(GenerationReport(None, (PREDICTION,)))
    with pytest.raises(RecoveryFailed, match=r"media|interrupted") as error:
        WaveSpeedSubmission(service_for(traffic), Mock()).retrieve(pending, PREDICTION)
    assert error.value.__context__ is None
    traffic.complete()


@pytest.mark.parametrize(("size", "allowed"), [(1_048_576, True), (1_048_577, False)])
def test_the_wavespeed_price_response_must_fit_the_json_limit(
    size: int, allowed: bool
) -> None:
    traffic = WaveSpeedExchanges()
    raw = json.dumps(capture("o2-one-wav")["reply"]).encode()
    traffic.replay("o2-one-wav", reply=raw.ljust(size))
    expected = PRICE if allowed else None
    assert (
        WaveSpeedSubmission(service_for(traffic), Mock()).check_price(REQUEST, 1)
        == expected
    )
    traffic.complete()


@pytest.mark.parametrize(
    ("length", "reason"), [(134_217_728, "interrupted"), (134_217_729, "limit")]
)
def test_a_short_download_and_an_oversize_wavespeed_original_are_distinct(
    length: int, reason: str
) -> None:
    traffic = WaveSpeedExchanges()
    traffic.expect("GET", MEDIA, b"RIFF", declared_length=length)
    with pytest.raises(RecoveryFailed, match=reason):
        service_for(traffic).download(MEDIA)
    traffic.complete()
