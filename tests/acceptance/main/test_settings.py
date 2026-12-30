from collections.abc import Callable, Iterator
from contextlib import closing
from functools import partial
from pathlib import Path
from secrets import token_hex
from threading import Event

import pytest

from bible_music.domain.usd import USD
from bible_music.generation_adapter.mureka_http import MurekaService
from bible_music.main.desktop import create_workspace_window
from tests.fixtures.mureka import Exchanges

from .conftest import REPEATED_WAV, TERMINAL_WAV, LocalKeychain
from .passages_scenario import PassagesScenario
from .qt_passages_driver import QtPassagesDriver

pytestmark = [
    pytest.mark.acceptance,
    pytest.mark.functional,
    pytest.mark.q2,
    pytest.mark.usefixtures("local_keys"),
]


@pytest.fixture
def workspaces(
    review_database: Path,
    tmp_path: Path,
    qt_wait: Callable[[Callable[[], bool]], bool],
    monkeypatch: pytest.MonkeyPatch,
) -> Iterator[tuple[PassagesScenario, PassagesScenario]]:
    with (
        closing(QtPassagesDriver(review_database, qt_wait, monkeypatch)) as first,
        closing(
            QtPassagesDriver(tmp_path / "other.sqlite", qt_wait, monkeypatch)
        ) as second,
    ):
        yield first, second


def test_each_workspace_remembers_its_own_generator(
    workspaces: tuple[PassagesScenario, PassagesScenario],
) -> None:
    first, second = workspaces
    first.open_workspace()
    first.expect_preference("macOS speech")
    second.open_workspace()
    second.choose_generator("Mureka · O2")
    second.restart()
    second.expect_preference("Mureka · O2")
    first.restart()
    first.expect_preference("macOS speech")


def test_switching_generator_preserves_an_interrupted_operation_and_a_finished_take(
    workspaces: tuple[PassagesScenario, PassagesScenario],
    local_keys: LocalKeychain,
) -> None:
    producer, _ = workspaces
    local_keys.locked = True
    audio = REPEATED_WAV.read_bytes()
    producer.use_local_voice(audio)
    producer.lose_second_speech_reply()
    producer.open_workspace()
    producer.start_passage("Studio edition 2026", "Titus 1:1", "1 Begin again today.")
    producer.preview_passage()
    producer.save_passage()
    producer.arrange_song_passage(1)
    producer.fix_structure("Verse only")
    producer.fix_prompt("The original direction.")
    producer.preview_arrangement()
    producer.approve_arrangement()
    producer.allow_attempts_per_song(3)
    take = producer.generate_spoken_take()
    producer.request_performance()
    producer.expect_generation_progress("Acceptance unknown", "$0.00 reserved")

    producer.restart()
    producer.choose_generator("Mureka · O2")
    producer.restart()
    producer.open_source_passage("Titus 1:1")
    producer.arrange_song_passage(1)
    producer.expect_mureka_blocked(remaining=1)
    producer.resume_generation()
    producer.expect_generation_progress("Acceptance unknown", "$0.00 reserved")
    producer.expect_generation_status("Local speech has no job history")
    producer.expect_mureka_blocked(remaining=1)
    producer.expect_spoken_words("Begin again today.")
    producer.back_to_song_passages()
    producer.open_song_passage(1)
    producer.open_registered_take(take)
    producer.expect_spoken_request("The original direction.", "Begin again today.")
    producer.audition_open_take(audio)

    producer.restart()
    producer.choose_generator("macOS speech")
    producer.open_source_passage("Titus 1:1")
    producer.arrange_song_passage(1)
    producer.expect_offline_offer(remaining=1)


def test_a_key_is_shared_even_when_another_workspace_is_closed(
    workspaces: tuple[PassagesScenario, PassagesScenario],
    local_keys: LocalKeychain,
    review_database: Path,
    tmp_path: Path,
    caplog: pytest.LogCaptureFixture,
) -> None:
    first, second = workspaces
    original, replacement = token_hex(), token_hex()
    first.open_workspace()
    first.expect_preference("macOS speech")
    second.open_workspace()
    second.choose_generator("Mureka · O2")
    second.expect_key_status("No key")
    second.enter_key(original)
    second.restart()
    second.expect_key_status("Configured locally")
    second.close()
    first.restart()
    first.choose_generator("Mureka · O2")
    first.expect_key_status("Avoid switching accounts")
    first.enter_key(replacement, confirm=False)
    first.remove_key(confirm=False)
    assert list(local_keys.keys.values()) == [original]
    first.enter_key(replacement)
    second.open_workspace()
    second.expect_key_status("Configured locally")
    assert list(local_keys.keys.values()) == [replacement]
    second.close()
    first.remove_key()
    second.open_workspace()
    second.expect_key_status("No key")
    local_keys.locked = True
    second.expect_key_status("unavailable")
    second.expect_key_status("unavailable", provider="WaveSpeed")
    second.choose_generator("macOS speech")
    second.restart()
    second.expect_preference("macOS speech")
    for key in (original, replacement):
        assert key not in caplog.text
        for database in (review_database, tmp_path / "other.sqlite"):
            assert key.encode() not in database.read_bytes()


def test_inspect_an_approved_song_offline_with_the_key_store_locked(
    workspaces: tuple[PassagesScenario, PassagesScenario],
    local_keys: LocalKeychain,
) -> None:
    producer, _ = workspaces
    producer.open_workspace()
    producer.choose_generator("Mureka · O2")
    local_keys.locked = True
    reads = local_keys.reads
    producer.restart()
    producer.start_passage("Studio edition 2026", "Titus 1:1", "1 Begin again today.")
    producer.preview_passage()
    producer.save_passage()
    producer.arrange_song_passage(1)
    producer.fix_structure("Repeated Scripture chorus")
    prompt = "  Muted brass.\nPiano\u00a0solo.  "
    producer.fix_prompt(prompt)
    producer.preview_arrangement()
    approval = producer.approve_arrangement()
    lyrics = "[Chorus]\nBegin\n\n[Verse]\nagain today.\n\n[Chorus]\nBegin"
    producer.expect_prepared_request(lyrics, prompt, "female", 2)
    producer.save_production_objective(3, automatic_review=False)
    producer.restart()
    producer.open_source_passage("Titus 1:1")
    producer.arrange_song_passage(1)
    producer.expect_prepared_request(lyrics, prompt, "female", 2)
    assert local_keys.reads == reads

    producer.fix_prompt("a" * 1025)
    producer.preview_arrangement()
    producer.approve_arrangement()
    producer.expect_request_conflict("prompt", "1025", "1024")
    producer.expect_production_objective(
        approval, "mureka · song · mureka-o2", 3, automatic_review=False
    )
    assert local_keys.reads == reads


@pytest.fixture
def mureka_workspaces(
    review_database: Path,
    tmp_path: Path,
    qt_wait: Callable[[Callable[[], bool]], bool],
    monkeypatch: pytest.MonkeyPatch,
) -> Iterator[tuple[PassagesScenario, PassagesScenario, Exchanges]]:
    traffic = Exchanges()
    service = MurekaService(
        traffic,
        lambda request, count: USD(90_000_000),
        traffic.charges.get,
    )
    create = partial(create_workspace_window, mureka_service=service)
    with (
        closing(
            QtPassagesDriver(review_database, qt_wait, monkeypatch, create)
        ) as producer,
        closing(
            QtPassagesDriver(tmp_path / "other.sqlite", qt_wait, monkeypatch)
        ) as other,
    ):
        yield producer, other, traffic


def test_authorize_only_the_inspected_pair_within_the_plan_budget(
    mureka_workspaces: tuple[PassagesScenario, PassagesScenario, Exchanges],
    local_keys: LocalKeychain,
) -> None:
    producer, _, traffic = mureka_workspaces
    key = token_hex()
    producer.open_workspace()
    producer.choose_generator("Mureka · O2")
    producer.enter_key(key)
    reads = local_keys.reads
    approve_verse(producer)
    producer.allow_attempts_per_song(1)
    producer.set_run_cap_cents(14)
    producer.inspect_request()
    producer.expect_pair_offer(remaining=1, enabled=False)
    producer.allow_attempts_per_song(5)
    producer.set_run_cap_cents(8)
    producer.expect_pair_offer(remaining=5, enabled=False)
    producer.set_run_cap_cents(14)
    producer.expect_pair_offer(remaining=5, enabled=True)
    assert local_keys.reads == reads
    expect_pair(traffic, key, {"id": "8100", "status": "queued"})
    producer.request_performance()
    traffic.charges["8100"] = USD(45_000_000)
    traffic.expect(
        "GET", "/v1/song/query/8100", key, {"id": "8100", "status": "running"}
    )
    producer.resume_generation()
    producer.expect_generation_progress("$0.045 settled", "Awaiting results")
    producer.expect_run_budget("$0.14", "$0.045", "$0.00", "$0.095")
    producer.inspect_request()
    producer.expect_pair_offer(remaining=3, enabled=True)
    expect_pair(traffic, key, None)
    producer.request_performance()
    producer.expect_generation_progress("Acceptance unknown", "$0.09 reserved")

    producer.restart()
    producer.open_source_passage("Titus 1:1")
    producer.arrange_song_passage(1)
    producer.inspect_request()
    producer.expect_pair_offer(remaining=1, enabled=False)
    producer.expect_run_budget("$0.14", "$0.045", "$0.09", "$0.005")
    traffic.complete()

    producer.use_local_voice(REPEATED_WAV.read_bytes())
    producer.restart()
    producer.choose_generator("macOS speech")
    producer.open_source_passage("Titus 1:1")
    producer.arrange_song_passage(1)
    producer.generate_spoken_take()
    producer.expect_run_budget("$0.14", "$0.045", "$0.09", "$0.005")
    producer.expect_spoken_words("We sing with joy give thanks.")
    traffic.complete()


def expect_pair(traffic: Exchanges, key: str, reply: object) -> None:
    traffic.expect(
        "POST",
        "/v1/song/generate",
        key,
        reply,
        body={
            "model": "mureka-o2",
            "lyrics": "[Verse]\nWe sing with joy give thanks.",
            "prompt": "Muted brass",
            "n": 2,
            "gender": "female",
            "stream": False,
        },
    )


def approve_verse(producer: PassagesScenario) -> tuple[str, str]:
    producer.start_passage(
        "Studio edition 2026", "Titus 1:1", "1 We sing with joy give thanks."
    )
    producer.preview_passage()
    producer.save_passage()
    producer.arrange_song_passage(1)
    producer.fix_structure("Verse only")
    producer.fix_prompt("Muted brass")
    producer.preview_arrangement()
    return producer.approve_arrangement()


def authorize_pair(
    producer: PassagesScenario, key: str, *, automatic_review: bool = False
) -> tuple[str, str]:
    producer.open_workspace()
    producer.choose_generator("Mureka · O2")
    producer.enter_key(key)
    approval = approve_verse(producer)
    producer.allow_attempts_per_song(2)
    producer.set_run_cap_cents(9)
    producer.inspect_request()
    if automatic_review:
        producer.review_generated_recordings_automatically()
    producer.request_performance()
    return approval


def test_losing_the_submission_reply_never_buys_another_pair_on_resume(
    mureka_workspaces: tuple[PassagesScenario, PassagesScenario, Exchanges],
) -> None:
    producer, other, traffic = mureka_workspaces
    key = token_hex()
    expect_pair(traffic, key, None)
    authorize_pair(producer, key)
    traffic.complete()
    producer.expect_generation_progress("Acceptance unknown", "$0.09 reserved")
    producer.close()
    other.open_workspace()
    other.enter_key(token_hex())
    producer.open_workspace()
    producer.choose_generator("macOS speech")
    producer.open_source_passage("Titus 1:1")
    producer.arrange_song_passage(1)
    producer.resume_generation()
    producer.expect_generation_status("No Mureka task ID")
    producer.expect_offline_offer(remaining=0)
    producer.expect_run_budget("$0.09", "$0.00", "$0.09", "$0.00")
    traffic.complete()


def test_resume_checks_the_saved_task_with_the_current_key_after_access_fails(
    mureka_workspaces: tuple[PassagesScenario, PassagesScenario, Exchanges],
) -> None:
    producer, other, traffic = mureka_workspaces
    key, replacement, rotated = token_hex(), token_hex(), token_hex()
    expect_pair(traffic, key, {"id": "8100", "status": "preparing"})
    authorize_pair(producer, key)
    producer.expect_generation_progress("$0.09 calculated", "Awaiting results")
    producer.close()
    other.open_workspace()
    other.enter_key(replacement)
    producer.open_workspace()
    producer.choose_generator("macOS speech")
    producer.open_source_passage("Titus 1:1")
    producer.arrange_song_passage(1)
    traffic.expect("GET", "/v1/song/query/8100", replacement, {}, status=401)
    producer.resume_generation()
    producer.expect_generation_status("Mureka authentication failed")
    producer.expect_run_budget("$0.09", "$0.00", "$0.00", "$0.00", calculated="$0.09")
    traffic.complete()
    traffic.expect("GET", "/v1/song/query/8100", replacement, {}, status=404)
    producer.resume_generation()
    producer.expect_generation_status("no usable reply")
    producer.expect_generation_progress("$0.09 calculated", "Awaiting results")
    traffic.complete()
    other.enter_key(rotated)
    traffic.expect(
        "GET", "/v1/song/query/8100", rotated, {"id": "8100", "status": "running"}
    )
    producer.resume_generation()
    producer.expect_generation_progress("$0.09 calculated", "Awaiting results")
    traffic.complete()


def expire_second_link(
    traffic: Exchanges,
    key: str,
    signature: str,
    first: bytes,
    receipt: USD | None,
    *,
    before_expiry: Callable[[], None] | None = None,
) -> None:
    if receipt is not None:
        traffic.charges["8100"] = receipt
    first_url = "https://audio.invalid/9101.wav"
    expired = f"https://audio.invalid/9102.wav?signature={signature}"
    saved = {"id": "9101", "wav_url": first_url}
    pending = {"id": "9102", "wav_url": expired}
    traffic.expect(
        "GET",
        "/v1/song/query/8100",
        key,
        {"id": "8100", "status": "succeeded", "choices": [saved, pending]},
    )
    traffic.expect("GET", first_url, None, first)
    traffic.expect(
        "GET",
        expired,
        None,
        {"message": "Expired"},
        status=403,
        before_reply=before_expiry,
    )


def renew_second_link(traffic: Exchanges, key: str, second: bytes) -> None:
    # The provider lists the missing choice first this time.
    saved = {"id": "9101", "wav_url": "https://audio.invalid/9101.wav"}
    renewed = "https://audio.invalid/renewed.wav"
    traffic.expect(
        "GET",
        "/v1/song/query/8100",
        key,
        {
            "id": "8100",
            "status": "succeeded",
            "choices": [{"id": "9102", "wav_url": renewed}, saved],
        },
    )
    traffic.expect("GET", renewed, None, second)


@pytest.mark.parametrize(
    ("receipt", "billing"),
    [(None, "$0.09 calculated"), (USD(45_000_000), "$0.045 settled")],
    ids=["calculated", "settled"],
)
def test_producer_recovers_a_pair_and_reviews_each_original_against_one_approval(
    mureka_workspaces: tuple[PassagesScenario, PassagesScenario, Exchanges],
    local_keys: LocalKeychain,
    review_database: Path,
    caplog: pytest.LogCaptureFixture,
    receipt: USD | None,
    billing: str,
) -> None:
    producer, _, traffic = mureka_workspaces
    first, second = REPEATED_WAV.read_bytes(), TERMINAL_WAV.read_bytes()
    key, signature = token_hex(), token_hex()
    # The replay for the second WAV already includes "with".
    producer.listener_hears("we sing joy give thanks")
    expect_pair(traffic, key, {"id": "8100", "status": "preparing"})
    approval = authorize_pair(producer, key)
    operation = producer.only_generation_operation()
    producer.expect_no_attempts_left()
    producer.expect_run_budget("$0.09", "$0.00", "$0.00", "$0.00", calculated="$0.09")

    expire_second_link(traffic, key, signature, first, receipt)
    producer.resume_generation()
    producer.expect_generation_progress(
        "1 of 2 recordings saved", "1 recording to retrieve", billing
    )
    producer.expect_generation_status("1 of 2 recordings available")
    producer.back_to_song_passages()
    producer.open_song_passage(1)
    saved = producer.wait_for_only_take()
    traffic.complete()

    producer.restart()
    producer.open_source_passage("Titus 1:1")
    producer.arrange_song_passage(1)
    producer.fix_structure("Repeated Scripture chorus")
    producer.fix_prompt("A different direction.")
    producer.preview_arrangement()
    assert producer.approve_arrangement() != approval
    renew_second_link(traffic, key, second)
    one, two = producer.resume_pair()
    assert one == saved and one != two
    assert producer.only_generation_operation() == operation
    producer.expect_no_attempts_left()
    producer.expect_generation_progress("2 of 2 recordings saved", billing)
    producer.expect_generation_finished()
    if receipt is None:
        producer.expect_run_budget(
            "$0.09", "$0.00", "$0.00", "$0.00", calculated="$0.09"
        )
    else:
        producer.expect_run_budget("$0.09", "$0.045", "$0.00", "$0.045")
    traffic.complete()

    producer.back_to_song_passages()
    producer.open_song_passage(1)
    producer.expect_takes(one, two)
    producer.open_registered_take(one)
    omission = producer.review_original(
        one, approval, operation, prompt="Muted brass", missing_word="with"
    )
    producer.open_registered_take(two)
    match = producer.review_original(two, approval, operation, prompt="Muted brass")

    local_keys.locked = True
    producer.restart()
    producer.open_source_passage("Titus 1:1")
    producer.open_song_passage(1)
    producer.expect_takes(one, two)
    producer.open_registered_take(one)
    producer.expect_saved_review(omission)
    producer.audition_open_take(first)
    producer.open_registered_take(two)
    producer.expect_saved_review(match)
    producer.audition_open_take(second)
    traffic.complete()
    for secret in (key, signature):
        assert secret not in caplog.text
        assert secret.encode() not in review_database.read_bytes()


def test_a_disputed_receipt_stays_visible_after_both_recordings_are_saved(
    mureka_workspaces: tuple[PassagesScenario, PassagesScenario, Exchanges],
) -> None:
    producer, _, traffic = mureka_workspaces
    key = token_hex()
    expect_pair(traffic, key, {"id": "8100", "status": "queued"})
    authorize_pair(producer, key)
    traffic.charges["8100"] = USD(90_000_001)
    first = "https://audio.invalid/first.wav"
    second = "https://audio.invalid/second.wav"
    traffic.expect(
        "GET",
        "/v1/song/query/8100",
        key,
        {
            "id": "8100",
            "status": "succeeded",
            "choices": [{"id": "a", "wav_url": first}, {"id": "b", "wav_url": second}],
        },
    )
    traffic.expect("GET", first, None, REPEATED_WAV.read_bytes())
    traffic.expect("GET", second, None, TERMINAL_WAV.read_bytes())

    one, two = producer.resume_pair()
    assert one != two
    producer.expect_generation_status("Conflicting receipt of $0.090000001")
    producer.restart()
    producer.open_source_passage("Titus 1:1")
    producer.arrange_song_passage(1)
    producer.expect_generation_progress(
        "2 of 2 recordings saved",
        "$0.09 calculated",
        "Conflicting receipt of $0.090000001",
    )
    producer.expect_generation_finished()
    producer.expect_run_budget("$0.09", "$0.00", "$0.00", "$0.00", calculated="$0.09")
    traffic.complete()


def test_the_first_review_can_finish_while_the_second_recording_is_still_downloading(
    mureka_workspaces: tuple[PassagesScenario, PassagesScenario, Exchanges],
) -> None:
    producer, _, traffic = mureka_workspaces
    key = token_hex()
    producer.listener_hears("we sing joy give thanks")
    expect_pair(traffic, key, {"id": "8100", "status": "preparing"})
    authorize_pair(producer, key, automatic_review=True)
    release = Event()

    def wait_for_first_review() -> None:
        assert release.wait(5)

    expire_second_link(
        traffic,
        key,
        token_hex(),
        REPEATED_WAV.read_bytes(),
        None,
        before_expiry=wait_for_first_review,
    )
    try:
        producer.start_resume()
        producer.expect_automatic_review_saved()
        producer.expect_generation_status("Resuming")
        producer.expect_listens(1)
    finally:
        release.set()
        producer.wait_for_generation()

    producer.expect_generation_progress(
        "1 of 2 recordings saved", "1 recording to retrieve"
    )
    producer.restart()
    producer.open_source_passage("Titus 1:1")
    producer.arrange_song_passage(1)
    renew_second_link(traffic, key, TERMINAL_WAV.read_bytes())
    one, two = producer.resume_pair()
    producer.expect_automatic_review_saved()
    producer.back_to_song_passages()
    producer.open_song_passage(1)
    producer.open_registered_take(one)
    producer.audition_saved_omission("with")
    producer.open_registered_take(two)
    producer.expect_saved_matching_review()
    producer.expect_listens(2)
    traffic.complete()


def test_a_delegated_pair_leaves_one_unused_choice_and_allows_independent_manual_work(
    mureka_workspaces: tuple[PassagesScenario, PassagesScenario, Exchanges],
) -> None:
    producer, _, traffic = mureka_workspaces
    key = token_hex()
    producer.open_workspace()
    producer.choose_generator("Mureka · O2")
    producer.enter_key(key)
    approve_verse(producer)
    producer.allow_attempts_per_song(5)
    producer.set_run_cap_cents(18)
    producer.save_production_objective(3, automatic_review=False)
    producer.expect_batch("3 remaining", "2 performances", "$0.09 maximum")
    expect_pair(traffic, key, {"id": "8100", "status": "queued"})
    producer.delegate_batch()
    producer.expect_batch("2 commissioned", "1 remaining", "requires 2", enabled=False)
    producer.inspect_request()
    producer.expect_pair_offer(remaining=3, enabled=True)
    expect_pair(traffic, key, None)
    producer.request_performance()
    producer.expect_run_budget("$0.18", "$0.00", "$0.09", "$0.00", calculated="$0.09")
    producer.expect_batch("2 commissioned", "0 held", "1 remaining", enabled=False)
