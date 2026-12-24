import json
from dataclasses import replace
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
from bible_music.generation_adapter.fal_generation import FalRecovery, FalSubmission
from bible_music.generation_adapter.fal_http import FalService
from tests.fixtures.fal_http import (
    ROUTES,
    STATUS,
    WAV_FILE,
    FalExchanges,
)

pytestmark = [pytest.mark.component, pytest.mark.q1]

RECORDING = Path(__file__).parents[2] / "fixtures/replays/repeated-chorus/take.wav"
REQUEST = GenerationRequest(
    ArrangementRevision("music", "3"),
    GeneratorIdentity("fal", "song", "mureka-o2"),
    "[Verse]\nHear me!",
    "  Écho\n ",
    "Display label only",
    "male",
)
SONG = SongPassage(PassagePlanRevision("plan", "1"), ScriptureRange("test", 0, 2))
QUOTE = GenerationQuote(
    REQUEST, Generation(SONG, 1), RequestPrice(USD(45_000_000), PriceBasis.ESTIMATE)
)
JOB = Evidence(Status.ACCEPTED, "job-1")
BODY = {
    "model": "mureka-o2",
    "lyrics": "[Verse]\nHear me!",
    "prompt": "  Écho\n ",
    "gender": "male",
    "output_format": "wav",
}


def test_only_the_authorized_check_discloses_the_song_for_account_pricing() -> None:
    traffic = FalExchanges()
    keys = Mock()
    keys.read_key.return_value = "test-key"
    service = FalService(
        traffic,
        lambda receive: SupplyKey(keys, "fal", receive),
        reads_usd="0",
    )
    generator = FalSubmission(service, Mock())
    assert generator.preview_price(REQUEST, 1) == RequestPrice(
        USD(45_000_000), PriceBasis.ESTIMATE
    )
    keys.read_key.assert_not_called()
    traffic.estimate(BODY, "0.048000001")
    assert generator.check_price(REQUEST, 1) == RequestPrice(
        USD(48_000_001), PriceBasis.ESTIMATE
    )
    keys.read_key.assert_called_once_with("fal")
    traffic.complete()


@pytest.mark.parametrize(
    ("status", "reply"),
    [
        (307, {}),
        (500, {"detail": "private"}),
        (200, b"not json"),
        (200, []),
        (200, TimeoutError("private")),
        (200, b"[" * 2000),
    ],
)
def test_a_failed_price_check_never_retries_or_falls_back_to_list_price(
    status: int, reply: object
) -> None:
    traffic = FalExchanges()
    traffic.estimate(BODY, "0.045", status=status, reply=reply)
    assert FalSubmission(service_for(traffic), Mock()).check_price(REQUEST, 1) is None
    traffic.complete()


def test_fal_cannot_quote_o2_when_the_endpoint_is_unavailable() -> None:
    """Sanitized 2026-12-21 estimate documented in docs/generation-provider-comparison.md."""
    capture = Path(__file__).parents[2] / "fixtures/replays/fal/o2-unavailable.json"
    exchange = json.loads(capture.read_text(encoding="utf-8"))
    traffic = FalExchanges()
    traffic.expect(**exchange, authorization="Key test-key")
    request = replace(
        REQUEST,
        lyrics=(
            "[Verse]\nA blue kite rises in the morning light\n"
            "A little silver bell rings out tonight"
        ),
        prompt="Bright acoustic folk, fingerpicked guitar",
        lead_vocal="female",
    )
    generator = FalSubmission(service_for(traffic), Mock())
    assert generator.check_price(request, 1) is None
    traffic.complete()


def service_for(traffic: FalExchanges, key: str = "test-key") -> FalService:
    keys = Mock()
    keys.read_key.return_value = key
    return FalService(
        traffic,
        lambda receive: SupplyKey(keys, "fal", receive),
        reads_usd="0",
    )


@pytest.mark.parametrize("key", ["", "bad\r\nkey", "Ü"])
def test_missing_or_unsafe_keys_stop_before_disclosing_the_input(key: str) -> None:
    traffic = FalExchanges()
    assert (
        FalSubmission(service_for(traffic, key), Mock()).check_price(REQUEST, 1) is None
    )
    traffic.complete()


def test_only_the_admitted_quote_can_start_a_private_submission() -> None:
    traffic = FalExchanges()
    ledger = Mock()
    traffic.submit(
        BODY,
        before_reply=lambda: ledger.begin_submission.assert_called_once_with(
            "run", "op", QUOTE
        ),
    )
    generator = FalSubmission(service_for(traffic), ledger)
    assert generator.submit_quoted("run", "op", QUOTE) == (GenerationReport(JOB), ())
    traffic.complete()


def test_refused_submission_cannot_reach_the_queue() -> None:
    traffic = FalExchanges()
    ledger = Mock()
    ledger.begin_submission.side_effect = ValueError("Already submitted")
    with pytest.raises(ValueError, match="Already submitted"):
        FalSubmission(service_for(traffic), ledger).submit_quoted("run", "op", QUOTE)
    traffic.complete()


@pytest.mark.parametrize(
    "quote",
    [
        replace(QUOTE, work=Generation(SONG, 2)),
        replace(QUOTE, price=RequestPrice(USD(45_000_000))),
        replace(QUOTE, request=replace(REQUEST, prompt=None)),
    ],
)
def test_submission_requires_an_estimate_for_one_supported_request(
    quote: GenerationQuote,
) -> None:
    traffic = FalExchanges()
    with pytest.raises(GenerationRejected, match="estimate"):
        FalSubmission(service_for(traffic), Mock()).submit_quoted("run", "op", quote)
    traffic.complete()


def progress(job: Evidence = JOB) -> GenerationProgress:
    operation = PaidOperation(Reservation("op", QUOTE.price, QUOTE.work), job)
    return GenerationProgress("run", REQUEST, operation)


@pytest.mark.parametrize(
    ("status", "reply"),
    [
        (200, TimeoutError("private")),
        (307, ROUTES),
        (403, ROUTES),
        (503, ROUTES),
        (200, {"request_id": "job-1"}),
        (200, ROUTES | {"request_id": None}),
        (200, ROUTES | {"status_url": "https://other.test/status"}),
        (
            200,
            ROUTES
            | {"response_url": "https://queue.fal.run/mureka/api/requests/another"},
        ),
    ],
)
def test_interrupted_or_untrusted_submission_stays_reserved_across_resume(
    status: int, reply: object
) -> None:
    traffic = FalExchanges()
    traffic.submit(BODY, status=status, reply=reply)
    generator = FalSubmission(service_for(traffic), Mock())
    report, recordings = generator.submit_quoted("run", "op", QUOTE)
    assert (report, recordings) == (GenerationReport(Evidence(Status.UNCERTAIN)), ())
    uncertain = progress(Evidence(Status.UNCERTAIN))
    assert uncertain.operation.held == USD(45_000_000)
    with pytest.raises(RecoveryFailed, match="request ID"):
        FalRecovery(service_for(traffic)).reconcile(uncertain)
    traffic.complete()


@pytest.mark.parametrize("state", ["IN_QUEUE", "IN_PROGRESS"])
def test_the_current_key_can_check_a_pending_job_once(
    state: str,
) -> None:
    traffic = FalExchanges()
    traffic.poll(state, key="replacement")
    recovery = FalRecovery(service_for(traffic, "replacement"))
    assert recovery.identity() == REQUEST.generator
    assert recovery.reconcile(progress()) == GenerationReport(None)
    traffic.complete()


@pytest.mark.parametrize("status", [401, 403, 404])
def test_denied_or_missing_job_cannot_end_recovery(status: int) -> None:
    traffic = FalExchanges()
    traffic.expect(
        "GET",
        STATUS,
        ROUTES | {"status": "COMPLETED"},
        status=status,
        authorization="Key test-key",
    )
    with pytest.raises(RecoveryFailed, match="queue"):
        FalRecovery(service_for(traffic)).reconcile(progress())
    traffic.complete()


@pytest.mark.parametrize(
    "change",
    [
        {"request_id": "other"},
        {"request_id": "earlier"},
        {"status_url": "https://wrong.test/status"},
        {"response_url": "https://other.test"},
        {"status_url": "bad"},
    ],
)
def test_a_mismatched_queue_report_cannot_redirect_the_result_read(
    change: dict[str, str],
) -> None:
    traffic = FalExchanges()
    traffic.poll(**change)
    with pytest.raises(RecoveryFailed, match="queue"):
        FalRecovery(service_for(traffic)).reconcile(progress())
    traffic.complete()


@pytest.mark.parametrize(
    ("status", "detail"), [(422, [{"msg": "private input"}]), (499, "cancelled")]
)
def test_a_confirmed_failed_result_finishes_at_the_calculated_cost(
    status: int, detail: object
) -> None:
    traffic = FalExchanges()
    traffic.completed({"detail": detail}, status=status)
    report = FalRecovery(service_for(traffic)).reconcile(progress())
    assert report == GenerationReport(None, ())
    finished = progress().advance(report)
    assert not finished.outstanding
    assert finished.operation.calculated == USD(45_000_000)
    traffic.complete()


@pytest.mark.parametrize(
    ("status", "reply"),
    [(404, {"detail": "private"}), (503, {}), (422, {}), (200, {"error": "private"})],
)
def test_missing_or_unreadable_result_metadata_leaves_the_original_outstanding(
    status: int, reply: object
) -> None:
    traffic = FalExchanges()
    traffic.completed(reply, status=status)
    with pytest.raises(RecoveryFailed, match="result") as failure:
        FalRecovery(service_for(traffic)).reconcile(progress())
    assert "private" not in str(failure.value)
    traffic.complete()


def test_resume_skips_a_finished_job() -> None:
    traffic = FalExchanges()
    recovery = FalRecovery(service_for(traffic))
    assert recovery.reconcile(
        progress().advance(GenerationReport(None, ()))
    ) == GenerationReport(None)
    traffic.complete()


def test_one_song_with_a_companion_wav_is_delivered_privately_once() -> None:
    wav = RECORDING.read_bytes()
    song = {
        "song_id": "song-9",
        "audio": {"content_type": "audio/mpeg", "url": "ignored"},
        "wav_audio": WAV_FILE,
    }
    traffic = FalExchanges()
    traffic.completed(song | {"songs": [song]})
    traffic.download(wav)
    recovery = FalRecovery(service_for(traffic))
    report = recovery.reconcile(progress())
    assert report == GenerationReport(None, ("song-9",))
    assert recovery.retrieve(progress().advance(report), "song-9") == wav
    traffic.complete()


def test_a_missing_original_can_be_read_after_restart_with_a_new_token() -> None:
    traffic = FalExchanges()
    traffic.completed({"song_id": None, "audio": WAV_FILE})
    traffic.download({"detail": "private"}, status=404, token="expired")
    original = FalRecovery(service_for(traffic))
    report = original.reconcile(progress())
    assert report == GenerationReport(None, ("request:job-1",))
    missing = progress().advance(report)
    with pytest.raises(RecoveryFailed, match="media"):
        original.retrieve(missing, "request:job-1")
    fresh = "https://v3b.fal.media/files/b/sample/recovered.wav"
    wav = RECORDING.read_bytes()
    traffic.completed({"audio": WAV_FILE | {"url": fresh}})
    traffic.download(wav, url=fresh, token="renewed")
    assert FalRecovery(service_for(traffic)).retrieve(missing, "request:job-1") == wav
    traffic.complete()


@pytest.mark.parametrize("replacement", ["changed", "switched"])
def test_resume_rejects_a_different_song(replacement: str) -> None:
    traffic = FalExchanges()
    traffic.completed({"song_id": replacement, "audio": WAV_FILE})
    missing = progress().advance(GenerationReport(None, ("original",)))
    with pytest.raises(RecoveryFailed, match="different"):
        FalRecovery(service_for(traffic)).retrieve(missing, "original")
    traffic.complete()


def test_links_cannot_be_reused_across_results_or_operations() -> None:
    traffic = FalExchanges()
    traffic.completed({"song_id": "one", "audio": WAV_FILE})
    recovery = FalRecovery(service_for(traffic))
    missing = progress().advance(recovery.reconcile(progress()))
    with pytest.raises(RecoveryFailed, match="pending"):
        recovery.retrieve(missing, "another")
    with pytest.raises(RecoveryFailed, match="original"):
        recovery.retrieve(replace(missing, run_id="other"), "one")
    traffic.complete()


@pytest.mark.parametrize("token", [None, "", "unsafe\nheader", "test-key", 1])
def test_no_api_key_or_invalid_bearer_reaches_the_download_host(token: object) -> None:
    traffic = FalExchanges()
    traffic.completed({"song_id": "one", "audio": WAV_FILE})
    traffic.token(token)
    missing = progress().advance(GenerationReport(None, ("one",)))
    with pytest.raises(RecoveryFailed, match="token"):
        FalRecovery(service_for(traffic)).retrieve(missing, "one")
    traffic.complete()


@pytest.mark.parametrize(("size", "allowed"), [(1_048_576, True), (1_048_577, False)])
def test_json_limit_is_enforced_on_the_wire(size: int, allowed: bool) -> None:
    traffic = FalExchanges()
    queued = json.dumps(ROUTES | {"status": "IN_QUEUE"}).encode()
    traffic.submit(BODY, reply=queued.ljust(size))
    submission = FalSubmission(service_for(traffic), Mock())
    expected = JOB if allowed else Evidence(Status.UNCERTAIN)
    assert submission.submit_quoted("run", "op", QUOTE) == (
        GenerationReport(expected),
        (),
    )
    traffic.complete()


@pytest.mark.parametrize(
    ("status", "raw"),
    [
        (307, b"redirect"),
        (200, b"ID3compressed"),
        (200, b""),
        (200, b"RIFF\x20\0\0\0WAVE"),
        (200, TimeoutError("secret test-key temporary original.wav")),
    ],
)
def test_no_redirect_lossy_or_interrupted_media_becomes_a_take(
    status: int, raw: object
) -> None:
    traffic = FalExchanges()
    traffic.completed({"song_id": "one", "audio": WAV_FILE})
    traffic.download(raw, status=status)
    missing = progress().advance(GenerationReport(None, ("one",)))
    with pytest.raises(RecoveryFailed, match=r"media|interrupted") as failure:
        FalRecovery(service_for(traffic)).retrieve(missing, "one")
    assert failure.value.__context__ is None
    traffic.complete()


@pytest.mark.parametrize(
    ("length", "reason"), [(134_217_728, "interrupted"), (134_217_729, "limit")]
)
def test_a_short_read_and_an_oversized_media_reply_are_distinct(
    length: int, reason: str
) -> None:
    traffic = FalExchanges()
    traffic.completed({"song_id": "one", "audio": WAV_FILE})
    traffic.download(b"RIFF", declared_length=length)
    pending = progress().advance(GenerationReport(None, ("one",)))
    with pytest.raises(RecoveryFailed, match=reason):
        FalRecovery(service_for(traffic)).retrieve(pending, "one")
    traffic.complete()


def test_an_unavailable_credential_rejects_before_submission_without_diagnostics() -> (
    None
):
    traffic = FalExchanges()
    keys = Mock()
    keys.read_key.side_effect = CredentialUnavailable("secret")
    service = replace(
        service_for(traffic), supply=lambda receive: SupplyKey(keys, "fal", receive)
    )
    with pytest.raises(GenerationRejected, match="fal key") as failure:
        FalSubmission(service, Mock()).submit_quoted("run", "op", QUOTE)
    assert "secret" not in str(failure.value)
    assert "test-key" not in repr(service_for(traffic).session())
    traffic.complete()


@pytest.mark.parametrize("status", [307, 503])
def test_a_valid_recording_from_an_unsuccessful_reply_is_not_delivered(
    status: int,
) -> None:
    traffic = FalExchanges()
    traffic.completed({"song_id": "one", "audio": WAV_FILE})
    traffic.download(RECORDING.read_bytes(), status=status)
    pending = progress().advance(GenerationReport(None, ("one",)))
    with pytest.raises(RecoveryFailed, match="media"):
        FalRecovery(service_for(traffic)).retrieve(pending, "one")
    traffic.complete()


def test_a_non_success_status_cannot_confirm_even_a_well_formed_price() -> None:
    traffic = FalExchanges()
    traffic.estimate(BODY, "0.045", status=307)
    assert FalSubmission(service_for(traffic), Mock()).check_price(REQUEST, 1) is None
    traffic.complete()


def test_late_cancellation_cannot_retract_an_identified_song() -> None:
    traffic = FalExchanges()
    traffic.completed({"detail": "cancelled"}, status=499)
    pending = progress().advance(GenerationReport(None, ("one",)))
    with pytest.raises(RecoveryFailed, match="conflict"):
        FalRecovery(service_for(traffic)).reconcile(pending)
    traffic.complete()


def test_the_local_offer_and_authorized_check_include_the_same_required_reads() -> None:
    traffic = FalExchanges()
    service = replace(service_for(traffic), reads_usd="0.000000001")
    generator = FalSubmission(service, Mock())
    expected = RequestPrice(USD(45_000_001), PriceBasis.ESTIMATE)
    assert generator.preview_price(REQUEST, 1) == expected
    traffic.complete()
    traffic.estimate(BODY, "0.045")
    assert generator.check_price(REQUEST, 1) == expected
    traffic.complete()
