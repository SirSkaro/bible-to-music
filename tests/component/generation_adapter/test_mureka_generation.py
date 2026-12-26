from collections.abc import Callable
from dataclasses import replace
from pathlib import Path
from unittest.mock import Mock

import pytest

from bible_music.app.generation.errors import GenerationRejected, RecoveryFailed
from bible_music.app.settings.commands import SupplyKeyCommand
from bible_music.app.settings.views import KeyStatusView
from bible_music.domain.arrangement import ArrangementRevision
from bible_music.domain.generation_progress import GenerationProgress, GenerationReport
from bible_music.domain.generation_request import GenerationRequest, GeneratorIdentity
from bible_music.domain.production_run import (
    Evidence,
    Generation,
    GenerationQuote,
    PaidOperation,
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
from bible_music.generation_adapter.mureka_generation import (
    MurekaRecovery,
    MurekaSubmission,
)
from bible_music.generation_adapter.mureka_http import MurekaService
from tests.fixtures.mureka import Exchanges

pytestmark = [pytest.mark.component, pytest.mark.q1]

RECORDING = Path(__file__).parents[2] / "fixtures/replays/repeated-chorus/take.wav"
O2 = GeneratorIdentity("mureka", "song", "mureka-o2")
REQUEST = GenerationRequest(
    ArrangementRevision("music", "3"),
    O2,
    "[Verse]\nHear me!",
    "  Écho\n ",
    "Display label only",
    "male",
)
SONG = SongPassage(PassagePlanRevision("plan", "1"), ScriptureRange("test", 0, 2))
QUOTE = GenerationQuote(REQUEST, Generation(SONG, 3), RequestPrice(USD(135_000_000)))
BODY = {
    "model": "mureka-o2",
    "prompt": "  Écho\n ",
    "lyrics": "[Verse]\nHear me!",
    "n": 3,
    "gender": "male",
    "stream": False,
}
JOB = Evidence(Status.ACCEPTED, "08100")
KEY = "synthetic-test-key"


def supply_key(
    receive: Callable[[str], None],
) -> Callable[[SupplyKeyCommand], KeyStatusView]:
    def supply(command: SupplyKeyCommand) -> KeyStatusView:
        receive(KEY)
        return KeyStatusView(True)

    return supply


def test_the_current_key_sends_the_admitted_quote_and_saves_the_task_identity() -> None:
    traffic = Exchanges()
    traffic.expect(
        "POST",
        "/v1/song/generate",
        KEY,
        {"id": "08100", "status": "preparing", "trace_id": "trace"},
        body=BODY,
    )
    supply = Mock(wraps=supply_key)
    ledger = Mock()
    service = MurekaService(
        traffic, lambda request, count: USD(45_000_000 * count), Mock()
    )
    generator = MurekaSubmission(service, supply, ledger)
    assert generator.identity() == O2
    assert generator.preview_price(REQUEST, 3) == RequestPrice(USD(135_000_000))
    assert generator.check_price(REQUEST, 3) == RequestPrice(USD(135_000_000))
    assert generator.submit_quoted("run", "pair", QUOTE) == (GenerationReport(JOB), ())
    supply.assert_called_once()
    ledger.begin_submission.assert_called_once_with("run", "pair", QUOTE)
    traffic.complete()


@pytest.mark.parametrize(
    ("status", "reply"),
    [
        (401, {"error": {"message": KEY}}),
        (429, {}),
        (503, {}),
        (200, None),
        (200, b"{"),
        (200, []),
        (200, {"trace_id": "trace"}),
        (200, {"id": 123}),
        (200, {"id": " "}),
    ],
)
def test_no_submission_error_or_unusable_reply_can_release_the_hold(
    status: int, reply: object
) -> None:
    traffic = Exchanges()
    traffic.expect("POST", "/v1/song/generate", KEY, reply, body=BODY, status=status)
    service = MurekaService(traffic, lambda request, count: USD(135_000_000), Mock())
    generator = MurekaSubmission(service, supply_key, Mock())
    assert generator.submit_quoted("run", "pair", QUOTE) == (
        GenerationReport(Evidence(Status.UNCERTAIN)),
        (),
    )
    traffic.complete()


@pytest.mark.parametrize(
    ("status", "reply", "reason"),
    [
        (401, {"error": {"message": KEY}}, "authentication"),
        (429, {"error": {"message": KEY}}, "rate or quota"),
        (100, {"id": "08100", "status": "running"}, "reply"),
        (201, {"id": "08100", "status": "running"}, "reply"),
        (503, {"id": "08100", "status": "running"}, "reply"),
        (404, {"message": KEY}, "reply"),
        (200, None, "reply"),
    ],
)
def test_failed_task_lookup_leaves_the_original_outstanding_without_leaking_the_key(
    status: int, reply: object, reason: str
) -> None:
    traffic = Exchanges()
    traffic.expect("GET", POLL, KEY, reply, status=status)
    with pytest.raises(RecoveryFailed, match=reason) as caught:
        recovery(traffic).reconcile(ACCEPTED)
    assert KEY not in str(caught.value)
    traffic.complete()


HELD = GenerationProgress(
    "run",
    REQUEST,
    PaidOperation(Reservation("pair", RequestPrice(USD(135_000_000)), QUOTE.work)),
)
ACCEPTED = HELD.advance(GenerationReport(JOB))
SUCCESS = {
    "id": "08100",
    "status": "succeeded",
    "choices": [
        {"id": "a", "wav_url": "https://audio.invalid/first.wav"},
        {"id": "b", "wav_url": "https://audio.invalid/b.wav"},
        {"id": "c", "wav_url": "https://audio.invalid/c.wav"},
    ],
}
POLL = "/v1/song/query/08100"


def recovery(traffic: Exchanges, charge: USD | None = None) -> MurekaRecovery:
    service = MurekaService(traffic, Mock(), lambda job: charge)
    return MurekaRecovery(service, supply_key)


@pytest.mark.parametrize("status", ["preparing", "queued", "running", "streaming"])
def test_partial_results_are_provisional_even_if_the_charge_is_known(
    status: str,
) -> None:
    traffic = Exchanges()
    traffic.expect("GET", POLL, KEY, dict(SUCCESS, status=status))
    generator = recovery(traffic, USD(45_000_000))
    assert generator.identity() == O2
    assert generator.reconcile(ACCEPTED) == GenerationReport(
        Evidence(Status.SETTLED, "08100", USD(45_000_000))
    )
    traffic.complete()


@pytest.mark.parametrize(
    ("status", "reason"),
    [
        ("failed", "failed"),
        ("cancelled", "cancelled"),
        ("timeouted", "timeouted"),
        ("mystery", "unknown"),
        (None, "unknown"),
    ],
)
def test_an_unresolved_task_preserves_attempts_and_has_no_inferred_final_set(
    status: str | None,
    reason: str,
) -> None:
    traffic = Exchanges()
    traffic.expect("GET", POLL, KEY, dict(SUCCESS, status=status))
    with pytest.raises(RecoveryFailed, match=reason + ".*unresolved"):
        recovery(traffic).reconcile(ACCEPTED)
    traffic.complete()


@pytest.mark.parametrize(
    "reply",
    [
        dict(SUCCESS, id="8100"),
        dict(SUCCESS, id="01000"),
        dict(SUCCESS, choices=None),
        dict(SUCCESS, choices=[1]),
        dict(SUCCESS, choices=[{}]),
        dict(SUCCESS, choices=[{"id": 2}]),
        dict(SUCCESS, choices=[{"id": " "}]),
        dict(SUCCESS, choices=[{"id": "a"}] * 3),
        dict(SUCCESS, choices=[{"id": i} for i in "abcd"]),
    ],
)
def test_only_the_original_task_and_a_complete_set_can_report_results(
    reply: object,
) -> None:
    traffic = Exchanges()
    traffic.expect("GET", POLL, KEY, reply)
    with pytest.raises(RecoveryFailed):
        recovery(traffic).reconcile(ACCEPTED)
    traffic.complete()


def test_a_changed_final_set_cannot_supply_even_a_familiar_recording() -> None:
    traffic = Exchanges()
    traffic.expect("GET", POLL, KEY, SUCCESS)
    known = ACCEPTED.advance(GenerationReport(None, ("a", "b", "other")))
    with pytest.raises(RecoveryFailed, match="different set"):
        recovery(traffic).retrieve(known, "a")
    traffic.complete()


def test_a_fresh_settlement_survives_a_failed_poll_and_a_zero_price_still_needs_evidence() -> (
    None
):
    traffic = Exchanges()
    traffic.expect("GET", POLL, KEY, None)
    free = replace(
        ACCEPTED,
        operation=PaidOperation(
            Reservation("pair", RequestPrice(USD(0)), QUOTE.work), JOB
        ),
    )
    assert recovery(traffic, USD(0)).reconcile(free) == GenerationReport(
        Evidence(Status.SETTLED, "08100", USD(0))
    )
    traffic.complete()


def test_recovery_has_no_lookup_without_the_original_task() -> None:
    traffic = Exchanges()
    generator = recovery(traffic)
    with pytest.raises(RecoveryFailed, match="No Mureka task ID"):
        generator.reconcile(HELD)
    traffic.complete()


def test_only_the_pending_original_in_this_operation_can_use_the_temporary_link() -> (
    None
):
    traffic = Exchanges()
    traffic.expect("GET", POLL, KEY, SUCCESS)
    generator = recovery(traffic)
    report = generator.reconcile(ACCEPTED)
    assert report == GenerationReport(None, ("a", "b", "c"))
    saved = ACCEPTED.advance(report)
    for other in (
        ACCEPTED,
        replace(saved, run_id="other"),
        replace(
            saved,
            operation=replace(saved.operation, evidence=replace(JOB, job_id="other")),
        ),
        replace(
            saved,
            operation=replace(
                saved.operation,
                reservation=replace(saved.operation.reservation, operation_id="other"),
            ),
        ),
    ):
        with pytest.raises(RecoveryFailed):
            generator.retrieve(other, "a")
    audio = RECORDING.read_bytes()
    traffic.expect("GET", "https://audio.invalid/first.wav", None, audio)
    assert generator.retrieve(saved, "a") == audio
    traffic.complete()


def test_a_finished_job_requires_no_further_access_or_settlement() -> None:
    from bible_music.domain.generation_progress import Recording

    traffic = Exchanges()
    known = replace(
        ACCEPTED,
        recordings=(
            Recording("a", "one"),
            Recording("b", "two"),
            Recording("c", "three"),
        ),
    )
    assert recovery(traffic, USD(45_000_000)).reconcile(known) == GenerationReport(None)
    traffic.complete()


def test_a_removed_or_locked_key_never_reuses_a_previous_credential() -> None:
    from bible_music.app.settings.errors import CredentialUnavailable

    traffic = Exchanges()
    supply = Mock(
        return_value=Mock(side_effect=[KeyStatusView(False), CredentialUnavailable()])
    )
    service = MurekaService(traffic, Mock(return_value=USD(135_000_000)), Mock())
    with pytest.raises(GenerationRejected, match="key"):
        MurekaSubmission(service, supply, Mock()).submit_quoted("run", "pair", QUOTE)
    with pytest.raises(RecoveryFailed, match="key"):
        MurekaRecovery(service, supply).reconcile(ACCEPTED)
    traffic.complete()


def test_a_preview_cannot_replace_a_missing_original_after_settlement() -> None:
    traffic = Exchanges()
    choices = [{"id": name, "url": "https://preview.invalid/"} for name in "abc"]
    traffic.expect("GET", POLL, KEY, dict(SUCCESS, choices=choices))
    paid = ACCEPTED.advance(
        GenerationReport(
            Evidence(Status.SETTLED, "08100", USD(45_000_000)), ("a", "b", "c")
        )
    )
    with pytest.raises(RecoveryFailed, match="fresh link"):
        recovery(traffic).retrieve(paid, "a")
    traffic.complete()


def test_an_interrupted_write_before_submission_cannot_send_the_request() -> None:
    traffic = Exchanges()
    ledger = Mock()
    ledger.begin_submission.side_effect = InterruptedError("Workspace closed")
    service = MurekaService(traffic, Mock(return_value=USD(135_000_000)), Mock())
    with pytest.raises(InterruptedError):
        MurekaSubmission(service, supply_key, ledger).submit_quoted(
            "run", "pair", QUOTE
        )
    traffic.complete()


def test_a_replaced_or_withdrawn_price_before_sending_does_not_start_work() -> None:
    traffic = Exchanges()
    for price in (None, USD(134_999_999), USD(135_000_001)):
        service = MurekaService(traffic, Mock(return_value=price), Mock())
        with pytest.raises(GenerationRejected, match="price"):
            MurekaSubmission(service, Mock(), Mock()).submit_quoted(
                "run", "pair", QUOTE
            )
    traffic.complete()


def test_independent_charge_lookup_failure_leaves_confirmed_originals_retrievable() -> (
    None
):
    traffic = Exchanges()
    duplicate = {"id": "a", "wav_url": "https://audio.invalid/first.wav"}
    choices = [duplicate, duplicate, {"id": "b"}, {"id": "c"}]
    traffic.expect(
        "GET", POLL, KEY, dict(SUCCESS, choices=choices, charge_billionths=0)
    )
    audio = RECORDING.read_bytes()
    traffic.expect("GET", "https://audio.invalid/first.wav", None, audio)
    unavailable = Mock(side_effect=RecoveryFailed("No settlement evidence."))
    service = MurekaService(traffic, Mock(), unavailable)
    generator = MurekaRecovery(service, supply_key)
    report = generator.reconcile(ACCEPTED)
    unavailable.assert_called_once_with("08100")
    assert report == GenerationReport(None, ("a", "b", "c"))
    assert generator.retrieve(ACCEPTED.advance(report), "a") == audio
    traffic.complete()


def test_a_receipt_above_the_maximum_cannot_block_the_original_jobs_three_results() -> (
    None
):
    traffic = Exchanges()
    traffic.expect("GET", POLL, KEY, SUCCESS)
    disputed = USD(135_000_001)
    generator = recovery(traffic, disputed)
    report = generator.reconcile(ACCEPTED)
    progress = ACCEPTED.advance(report)
    assert progress.pending == ("a", "b", "c")
    assert progress.operation.evidence == JOB
    assert progress.operation.calculated == USD(135_000_000)
    assert progress.operation.disputed_charge == disputed
    audio = RECORDING.read_bytes()
    traffic.expect("GET", "https://audio.invalid/first.wav", None, audio)
    assert generator.retrieve(progress, "a") == audio
    traffic.complete()


def test_a_confirmed_debit_survives_a_failed_task_read_and_is_not_requested_again() -> (
    None
):
    traffic = Exchanges()
    traffic.expect("GET", POLL, KEY, None, status=503)
    charge = Mock(return_value=USD(70_000_000))
    service = MurekaService(traffic, Mock(), charge)
    report = MurekaRecovery(service, supply_key).reconcile(ACCEPTED)
    settled = ACCEPTED.advance(report)
    assert settled.operation.evidence == Evidence(
        Status.SETTLED, "08100", USD(70_000_000)
    )
    assert settled.recordings is None and settled.outstanding
    traffic.expect("GET", POLL, KEY, SUCCESS)
    resumed = MurekaRecovery(service, supply_key).reconcile(settled)
    assert settled.advance(resumed).pending == ("a", "b", "c")
    charge.assert_called_once_with("08100")
    traffic.complete()
