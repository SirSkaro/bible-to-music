"""Offline WaveSpeed generation through the workspace, including recovery after restart."""

from collections.abc import Callable, Iterator
from contextlib import closing
from functools import partial
from pathlib import Path

import pytest
from PySide6.QtCore import QTimer

from bible_music.credential_adapter.credentials import SystemCredentials
from bible_music.main import desktop
from bible_music.storage_adapter.sqlite import connect
from bible_music.storage_adapter.wavpack import WavPackCodec
from tests.fixtures.wavespeed import WaveSpeedStudio

from .conftest import REPEATED_WAV, LocalKeychain
from .passages_scenario import PassagesScenario
from .qt_passages_driver import QtPassagesDriver

pytestmark = [pytest.mark.acceptance, pytest.mark.functional, pytest.mark.q2]


@pytest.fixture
def wavespeed(
    local_keys: LocalKeychain, monkeypatch: pytest.MonkeyPatch
) -> Iterator[WaveSpeedStudio]:
    """The installed desktop must never fall back to real keys or live HTTPS."""
    studio = WaveSpeedStudio(SystemCredentials(lambda: local_keys))
    monkeypatch.setattr(desktop, "HTTPSConnection", studio.connect)
    yield studio
    studio.complete()


class Alarm(QTimer):
    """Deliver timer events on the GUI thread using the provider's virtual clock."""

    def __init__(self, now: Callable[[], float]) -> None:
        super().__init__()
        self._now = now
        self.deadline: float | None = None

    def start(self, milliseconds: int) -> None:
        self.deadline = self._now() + milliseconds / 1000

    def stop(self) -> None:
        self.deadline = None

    def fire(self) -> None:
        assert self.deadline is not None and self.deadline <= self._now()
        self.stop()
        self.timeout.emit()


@pytest.fixture
def alarms() -> list[Alarm]:
    return []


@pytest.fixture
def producer(
    review_database: Path,
    qt_wait: Callable[[Callable[[], bool]], bool],
    monkeypatch: pytest.MonkeyPatch,
    wavespeed: WaveSpeedStudio,
    alarms: list[Alarm],
) -> Iterator[PassagesScenario]:
    def timer() -> Alarm:
        alarm = Alarm(wavespeed.now)
        alarms.append(alarm)
        return alarm

    monkeypatch.setattr(desktop, "time", wavespeed.now)
    create = partial(desktop.create_workspace_window, recovery_timer=timer)
    with closing(
        QtPassagesDriver(review_database, qt_wait, monkeypatch, create)
    ) as driver:
        yield driver


def inspect_estimate(producer: PassagesScenario, amount: str) -> None:
    producer.inspect_estimate(
        amount,
        generator="wavespeed · song · mureka-o2",
        settings="WAV · No separate vocal preference",
        prompt="Bright acoustic folk",
        lyrics="[Verse]\nThe dawn lights the valley",
    )


def inspect_song(producer: PassagesScenario, *, two_songs: bool = False) -> None:
    producer.open_workspace()
    producer.choose_generator("WaveSpeed · Mureka O2")
    producer.enter_key("test-key", provider="WaveSpeed")
    arrange_song(producer, two_songs=two_songs)


def arrange_song(
    producer: PassagesScenario, *, two_songs: bool = False
) -> tuple[str, str]:
    producer.start_passage(
        "Studio edition 2026",
        "Titus 1:1-2" if two_songs else "Titus 1:1",
        "1 The dawn lights the valley" + (" 2 The hills sing." if two_songs else ""),
    )
    producer.allow_any_word()
    if two_songs:
        producer.preview_passage()
        producer.pin_cut_after("valley")
    producer.preview_passage()
    producer.save_passage()
    producer.arrange_song_passage(1)
    producer.fix_structure("Verse only")
    producer.fix_prompt("Bright acoustic folk")
    producer.preview_arrangement()
    approval = producer.approve_arrangement()
    producer.allow_attempts_per_song(1)
    producer.set_run_cap_cents(100)
    inspect_estimate(producer, "$0.07")
    return approval


def direct_second_song(producer: PassagesScenario) -> None:
    producer.back_to_song_passages()
    producer.arrange_song_passage(2)
    producer.fix_structure("Verse only")
    producer.fix_prompt("Quiet piano")


def test_saving_a_production_objective_commissions_nothing(
    producer: PassagesScenario, wavespeed: WaveSpeedStudio, local_keys: LocalKeychain
) -> None:
    producer.open_workspace()
    producer.choose_generator("WaveSpeed · Mureka O2")
    approval = arrange_song(producer)
    reads = local_keys.reads
    producer.save_production_objective(5, automatic_review=True)
    producer.expect_production_objective(
        approval, "wavespeed · song · mureka-o2", 5, automatic_review=True
    )
    producer.allow_attempts_per_song(2)
    producer.set_run_cap_cents(50)
    assert local_keys.reads == reads
    producer.restart()
    assert local_keys.reads == reads
    producer.choose_generator("macOS speech")
    reads = local_keys.reads
    producer.open_source_passage("Titus 1:1")
    producer.arrange_song_passage(1)
    producer.expect_production_objective(
        approval, "wavespeed · song · mureka-o2", 5, automatic_review=True
    )
    producer.expect_offline_offer(remaining=3)
    producer.back_to_song_passages()
    assert "Production objectives · 1" in producer.delete_source_passage()
    assert local_keys.reads == reads
    wavespeed.complete()


def test_delegating_a_batch_commissions_one_request_at_a_time(
    producer: PassagesScenario, wavespeed: WaveSpeedStudio
) -> None:
    inspect_song(producer)
    producer.allow_attempts_per_song(3)
    producer.save_production_objective(2, automatic_review=True)
    producer.expect_batch("0 commissioned", "2 remaining", "$0.07 estimate")
    wavespeed.discounted_estimate(0.035)
    wavespeed.accept()
    producer.delegate_batch()
    producer.expect_batch("1 commissioned", "0 held", "1 remaining", "$0.07 estimate")
    producer.pause_batch()
    producer.expect_batch("Batch paused", "1 remaining", enabled=False)
    wavespeed.complete()

    producer.restart()
    producer.open_source_passage("Titus 1:1")
    producer.arrange_song_passage(1)
    producer.expect_run_budget("$1.00", "$0.00", "$0.00", "$0.965", calculated="$0.035")
    producer.expect_batch(
        "Batch paused", "1 commissioned", "1 remaining", enabled=False
    )
    producer.resume_batch()
    producer.expect_batch("1 commissioned", "1 remaining", "$0.07 estimate")
    wavespeed.complete()
    wavespeed.list_price_estimate()
    wavespeed.accept()
    producer.commission_next_request()
    producer.expect_batch(
        "2 commissioned", "0 remaining", "Batch complete", enabled=False
    )
    wavespeed.complete()


def test_the_installed_generator_uses_only_its_own_settings_key(
    producer: PassagesScenario, wavespeed: WaveSpeedStudio, local_keys: LocalKeychain
) -> None:
    producer.open_workspace()
    producer.expect_preference("macOS speech")
    producer.enter_key("direct-only", provider="Mureka")
    producer.expect_key_status("No key", provider="WaveSpeed")
    producer.choose_generator("WaveSpeed · Mureka O2")
    reads = local_keys.reads
    arrange_song(producer)
    assert local_keys.reads == reads
    producer.request_performance()
    producer.expect_generation_status("Price check unavailable. Nothing submitted.")
    wavespeed.complete()

    producer.restart()
    producer.enter_key("old-key", provider="WaveSpeed")
    producer.expect_key_status("Configured locally", provider="WaveSpeed")
    producer.enter_key("test-key", provider="WaveSpeed")
    producer.open_source_passage("Titus 1:1")
    producer.arrange_song_passage(1)
    producer.allow_attempts_per_song(1)
    producer.set_run_cap_cents(100)
    inspect_estimate(producer, "$0.07")
    wavespeed.complete()
    wavespeed.list_price_estimate()
    wavespeed.accept()
    producer.request_performance()
    producer.expect_generation_progress("$0.07 calculated", "Awaiting results")
    producer.restart()
    producer.remove_key(provider="WaveSpeed")
    producer.expect_key_status("No key", provider="WaveSpeed")
    producer.expect_key_status("Configured locally", provider="Mureka")
    assert local_keys.keys == {("Bible Music", "mureka"): "direct-only"}
    wavespeed.complete()


def test_a_changed_estimate_needs_fresh_consent_and_a_receipt_is_optional(
    producer: PassagesScenario, wavespeed: WaveSpeedStudio, local_keys: LocalKeychain
) -> None:
    audio = REPEATED_WAV.read_bytes()
    inspect_song(producer)
    wavespeed.complete()

    wavespeed.incomplete_estimate()
    producer.request_performance()
    producer.expect_generation_status("Price check unavailable")
    wavespeed.complete()

    inspect_estimate(producer, "$0.07")
    wavespeed.discounted_estimate(0.035)
    producer.request_performance()
    producer.expect_generation_status("Price changed")
    wavespeed.complete()

    inspect_estimate(producer, "$0.035")
    wavespeed.discounted_estimate(0.034999999)
    producer.request_performance()
    producer.expect_generation_status("Price changed")
    wavespeed.complete()

    inspect_estimate(producer, "$0.034999999")
    wavespeed.discounted_estimate(0.034999999)
    wavespeed.accept()
    producer.request_performance()
    producer.expect_generation_progress(
        "$0.034999999 calculated from the estimate", "Awaiting results"
    )
    wavespeed.complete()

    wavespeed.deliver(audio)
    producer.resume_generation()
    take = producer.wait_for_saved_take()
    wavespeed.complete()
    producer.expect_generation_progress(
        "$0.034999999 calculated from the estimate", "1 of 1 recording saved"
    )
    producer.expect_generation_finished()

    reads = local_keys.reads
    local_keys.locked = True
    producer.restart()
    producer.open_source_passage("Titus 1:1")
    producer.arrange_song_passage(1)
    producer.expect_run_budget(
        "$1.00", "$0.00", "$0.00", "$0.965000001", calculated="$0.034999999"
    )
    producer.expect_generation_progress(
        "$0.034999999 calculated from the estimate", "1 of 1 recording saved"
    )
    producer.expect_generation_finished()
    producer.back_to_song_passages()
    producer.open_song_passage(1)
    producer.expect_takes(take)
    producer.open_registered_take(take)
    producer.audition_open_take(audio)
    assert local_keys.reads == reads
    wavespeed.complete()


def test_losing_the_reply_keeps_both_holds_without_buying_another_song(
    producer: PassagesScenario, wavespeed: WaveSpeedStudio, local_keys: LocalKeychain
) -> None:
    inspect_song(producer)
    wavespeed.list_price_estimate()
    with wavespeed.lose_submission_reply() as reply:
        producer.start_generation()
        reply.wait_for_request()
        producer.try_generate_again()
        producer.expect_generation_status("Generating")
        with producer.another_session() as other:
            other.choose_generator("macOS speech")
            other.open_source_passage("Titus 1:1")
            other.arrange_song_passage(1)
            other.expect_no_attempts_left()
            other.expect_run_budget("$1.00", "$0.00", "$0.07", "$0.93")

    producer.wait_for_generation()
    producer.expect_generation_progress("Acceptance unknown", "$0.07 reserved")
    wavespeed.complete()

    for _ in range(2):
        producer.restart()
        producer.expect_preference("macOS speech")
        producer.open_source_passage("Titus 1:1")
        producer.arrange_song_passage(1)
        reads = local_keys.reads
        producer.resume_generation()
        producer.expect_generation_status(
            "No usable WaveSpeed prediction ID. Do not resubmit."
        )
        producer.expect_generation_progress("Acceptance unknown", "$0.07 reserved")
        producer.expect_no_attempts_left()
        producer.expect_run_budget("$1.00", "$0.00", "$0.07", "$0.93")
        assert local_keys.reads == reads
        wavespeed.complete()


def test_close_during_an_interrupted_download_then_recover_the_original_once(
    producer: PassagesScenario, wavespeed: WaveSpeedStudio, local_keys: LocalKeychain
) -> None:
    audio = REPEATED_WAV.read_bytes()
    inspect_song(producer)
    wavespeed.list_price_estimate()
    wavespeed.accept()
    producer.request_performance()
    producer.expect_generation_progress("$0.07 calculated", "Awaiting results")

    with wavespeed.interrupt_download() as reply:
        producer.start_resume()
        reply.wait_for_request()
        producer.try_resume_again()
        producer.expect_generation_status("Resuming")
        with producer.another_session() as other:
            other.choose_generator("macOS speech")
            other.open_source_passage("Titus 1:1")
            other.arrange_song_passage(1)
            other.expect_generation_progress("1 recording to retrieve")
        producer.request_close_while_busy()
    producer.wait_for_close()
    wavespeed.complete()

    wavespeed.replace_key()
    producer.open_workspace()
    producer.expect_preference("macOS speech")
    producer.open_source_passage("Titus 1:1")
    producer.arrange_song_passage(1)
    producer.expect_generation_progress(
        "0 of 1 recording saved", "1 recording to retrieve"
    )
    producer.expect_run_budget("$1.00", "$0.00", "$0.00", "$0.93", calculated="$0.07")
    producer.expect_no_attempts_left()
    wavespeed.advance(1.999)
    producer.resume_generation()
    producer.expect_generation_status("Wait before checking again")
    wavespeed.complete()
    wavespeed.advance(0.001)
    wavespeed.deliver(audio)
    producer.resume_generation()
    take = producer.wait_for_saved_take()
    producer.expect_generation_finished()
    producer.expect_no_attempts_left()
    producer.expect_run_budget("$1.00", "$0.00", "$0.00", "$0.93", calculated="$0.07")
    wavespeed.complete()

    reads = local_keys.reads
    local_keys.locked = True
    producer.restart()
    producer.open_source_passage("Titus 1:1")
    producer.open_song_passage(1)
    producer.expect_takes(take)
    producer.open_registered_take(take)
    producer.audition_open_take(audio)
    assert local_keys.reads == reads
    wavespeed.complete()


def test_an_outstanding_request_survives_reopening_without_its_generator(
    producer: PassagesScenario,
    wavespeed: WaveSpeedStudio,
    review_database: Path,
    qt_wait: Callable[[Callable[[], bool]], bool],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    inspect_song(producer)
    wavespeed.list_price_estimate()
    wavespeed.accept()
    producer.request_performance()
    producer.close()
    wavespeed.complete()

    without_wavespeed = partial(desktop.create_workspace_window, install_wavespeed=None)
    with closing(
        QtPassagesDriver(review_database, qt_wait, monkeypatch, without_wavespeed)
    ) as offline:
        offline.open_workspace()
        offline.open_source_passage("Titus 1:1")
        offline.arrange_song_passage(1)
        offline.expect_generation_progress("$0.07 calculated", "Awaiting results")
        offline.expect_resume_unavailable()

    producer.open_workspace()
    producer.open_source_passage("Titus 1:1")
    producer.arrange_song_passage(1)
    wavespeed.deliver(REPEATED_WAV.read_bytes())
    producer.resume_generation()
    producer.wait_for_saved_take()
    producer.expect_generation_finished()
    wavespeed.complete()


def test_the_producer_can_finish_generation_when_the_workspace_preference_is_unreadable(
    producer: PassagesScenario,
    wavespeed: WaveSpeedStudio,
    review_database: Path,
    local_keys: LocalKeychain,
) -> None:
    inspect_song(producer)
    wavespeed.list_price_estimate()
    wavespeed.accept()
    producer.request_performance()
    wavespeed.complete()
    with connect(review_database) as connection:
        connection.execute("UPDATE workspace_generator SET generator = ''")

    reads = local_keys.reads
    producer.restart()
    producer.open_source_passage("Titus 1:1")
    producer.arrange_song_passage(1)
    producer.expect_generation_progress("$0.07 calculated", "Awaiting results")
    producer.expect_no_attempts_left()
    assert local_keys.reads == reads
    wavespeed.complete()

    wavespeed.deliver(REPEATED_WAV.read_bytes())
    producer.resume_generation()
    producer.wait_for_saved_take()
    producer.expect_generation_progress("1 of 1 recording saved")
    producer.expect_generation_finished()
    wavespeed.complete()


def test_an_incomplete_frame_leaves_the_paid_result_available_after_restart(
    producer: PassagesScenario, wavespeed: WaveSpeedStudio
) -> None:
    inspect_song(producer)
    wavespeed.list_price_estimate()
    wavespeed.accept()
    producer.request_performance()

    audio = REPEATED_WAV.read_bytes()
    wavespeed.deliver_partial_frame(audio)
    producer.resume_generation()
    producer.expect_generation_status("complete PCM WAV")
    producer.expect_generation_progress(
        "0 of 1 recording saved", "1 recording to retrieve"
    )
    wavespeed.complete()

    producer.restart()
    producer.open_source_passage("Titus 1:1")
    producer.arrange_song_passage(1)
    wavespeed.advance(2)
    wavespeed.deliver(audio)
    producer.resume_generation()
    take = producer.wait_for_saved_take()
    producer.expect_generation_finished()
    producer.expect_no_attempts_left()
    producer.expect_run_budget("$1.00", "$0.00", "$0.00", "$0.93", calculated="$0.07")
    producer.back_to_song_passages()
    producer.open_song_passage(1)
    producer.expect_takes(take)
    producer.open_registered_take(take)
    producer.audition_open_take(audio)
    wavespeed.complete()


def test_resuming_too_soon_keeps_the_purchase_and_waits_for_the_next_check(
    producer: PassagesScenario, wavespeed: WaveSpeedStudio
) -> None:
    inspect_song(producer)
    wavespeed.list_price_estimate()
    wavespeed.accept()
    producer.request_performance()
    wavespeed.rate_limit(7)
    producer.resume_generation()
    producer.expect_generation_status("temporarily unavailable")
    wavespeed.complete()
    producer.restart()
    producer.open_source_passage("Titus 1:1")
    producer.arrange_song_passage(1)
    wavespeed.advance(6)
    producer.resume_generation()
    producer.expect_generation_status("Wait before checking again")
    wavespeed.complete()

    wavespeed.advance(1)
    wavespeed.processing()
    producer.resume_generation()
    producer.expect_generation_progress("$0.07 calculated", "Awaiting results")
    wavespeed.complete()

    producer.resume_generation()
    producer.expect_generation_status("Wait before checking again")
    producer.expect_no_attempts_left()
    wavespeed.complete()


def test_deleted_before_results_ends_delivery_and_keeps_the_calculation_after_restart(
    producer: PassagesScenario, wavespeed: WaveSpeedStudio
) -> None:
    inspect_song(producer)
    wavespeed.list_price_estimate()
    wavespeed.accept()
    producer.request_performance()
    wavespeed.deleted()
    producer.resume_generation()
    producer.expect_generation_finished()
    producer.expect_generation_status("WaveSpeed deleted the prediction")
    wavespeed.complete()

    producer.restart()
    producer.open_source_passage("Titus 1:1")
    producer.arrange_song_passage(1)
    producer.expect_generation_progress(
        "$0.07 calculated", "WaveSpeed deleted the prediction"
    )
    producer.expect_generation_finished()
    producer.expect_no_attempts_left()
    producer.expect_run_budget("$1.00", "$0.00", "$0.00", "$0.93", calculated="$0.07")
    wavespeed.complete()


def test_deletion_after_a_broken_link_retires_the_known_recording(
    producer: PassagesScenario, wavespeed: WaveSpeedStudio
) -> None:
    inspect_song(producer)
    wavespeed.list_price_estimate()
    wavespeed.accept()
    producer.request_performance()
    wavespeed.expired_link()
    producer.resume_generation()
    producer.expect_generation_progress("1 recording to retrieve")
    wavespeed.complete()

    wavespeed.advance(2)
    wavespeed.deleted()
    producer.resume_generation()
    producer.expect_generation_finished()
    producer.expect_generation_progress(
        "$0.07 calculated", "WaveSpeed deleted the prediction"
    )
    producer.expect_no_attempts_left()
    wavespeed.complete()


def test_the_first_song_arrives_while_the_producer_directs_the_second(
    producer: PassagesScenario, wavespeed: WaveSpeedStudio, alarms: list[Alarm]
) -> None:
    inspect_song(producer, two_songs=True)
    producer.set_recording_limit(1_000_000)
    wavespeed.list_price_estimate()
    wavespeed.accept()
    producer.request_performance()
    direct_second_song(producer)

    audio = REPEATED_WAV.read_bytes()
    wavespeed.deliver(audio)
    wavespeed.advance(2)
    alarms[-1].fire()
    producer.expect_recording_usage(len(WavPackCodec().encode(audio)), 1_000_000)
    producer.preview_arrangement()
    producer.approve_arrangement()
    producer.inspect_estimate(
        "$0.07",
        generator="wavespeed · song · mureka-o2",
        settings="WAV · No separate vocal preference",
        prompt="Quiet piano",
        lyrics="[Verse]\nThe hills sing.",
    )
    producer.back_to_song_passages()
    producer.arrange_song_passage(1)
    producer.expect_generation_progress("1 of 1 recording saved")
    producer.expect_generation_finished()
    wavespeed.complete()


def test_reopening_finishes_the_original_purchase_without_visiting_the_song(
    producer: PassagesScenario,
    wavespeed: WaveSpeedStudio,
    alarms: list[Alarm],
    qt_wait: Callable[[Callable[[], bool]], bool],
) -> None:
    inspect_song(producer)
    producer.set_recording_limit(1_000_000)
    alarms[-1].fire()
    wavespeed.list_price_estimate()
    wavespeed.accept()
    producer.request_performance()
    wavespeed.rate_limit(7)
    alarms[-1].fire()
    assert qt_wait(lambda: alarms[-1].deadline == 107)
    wavespeed.complete()
    producer.close()
    assert alarms[-1].deadline is None

    wavespeed.replace_key()
    wavespeed.advance(6)
    producer.open_workspace()
    producer.choose_generator("macOS speech")
    alarms[-1].fire()
    assert qt_wait(lambda: alarms[-1].deadline == 107)
    wavespeed.complete()

    wavespeed.advance(1)
    audio = REPEATED_WAV.read_bytes()
    wavespeed.deliver(audio)
    alarms[-1].fire()
    producer.expect_recording_usage(len(WavPackCodec().encode(audio)), 1_000_000)
    producer.open_source_passage("Titus 1:1")
    producer.arrange_song_passage(1)
    producer.expect_generation_progress("$0.07 calculated", "1 of 1 recording saved")
    producer.expect_generation_finished()
    wavespeed.complete()


def test_the_selected_request_finishes_as_the_producer_inspects_a_newer_approval(
    producer: PassagesScenario,
    wavespeed: WaveSpeedStudio,
    alarms: list[Alarm],
) -> None:
    inspect_song(producer)
    wavespeed.list_price_estimate()
    wavespeed.accept()
    producer.request_performance()
    producer.fix_prompt("Quiet piano")
    producer.preview_arrangement()
    producer.approve_arrangement()
    producer.expect_generation_progress("Awaiting results")

    wavespeed.deliver(REPEATED_WAV.read_bytes())
    alarms[-1].fire()
    take = producer.wait_for_saved_take()
    producer.expect_generation_progress("$0.07 calculated", "1 of 1 recording saved")
    producer.expect_generation_finished()
    producer.back_to_song_passages()
    producer.open_song_passage(1)
    producer.expect_takes(take)
    wavespeed.complete()


def test_manual_resume_during_automatic_retrieval_cannot_start_a_second_download(
    producer: PassagesScenario,
    wavespeed: WaveSpeedStudio,
    alarms: list[Alarm],
    qt_wait: Callable[[Callable[[], bool]], bool],
) -> None:
    inspect_song(producer)
    wavespeed.list_price_estimate()
    wavespeed.accept()
    producer.request_performance()
    with wavespeed.interrupt_download() as reply:
        alarms[-1].fire()
        assert qt_wait(reply.requested)
        wavespeed.advance(3)
        producer.resume_generation()
        producer.expect_generation_status("Already recovering")
        producer.back_to_song_passages()
        producer.request_close_while_busy()
    producer.wait_for_close()
    assert alarms[-1].deadline is None
    wavespeed.complete()


def test_a_second_song_finishes_during_a_slow_download_and_only_the_first_needs_recovery(
    producer: PassagesScenario,
    wavespeed: WaveSpeedStudio,
    alarms: list[Alarm],
    qt_wait: Callable[[Callable[[], bool]], bool],
) -> None:
    inspect_song(producer, two_songs=True)
    producer.set_recording_limit(1_000_000)
    wavespeed.list_price_estimate()
    wavespeed.accept()
    producer.request_performance()
    audio = REPEATED_WAV.read_bytes()
    with wavespeed.interrupt_download() as reply:
        alarms[-1].fire()
        assert qt_wait(reply.requested)
        wavespeed.advance(3)
        direct_second_song(producer)
        producer.preview_arrangement()
        producer.approve_arrangement()
        producer.inspect_estimate(
            "$0.07",
            generator="wavespeed · song · mureka-o2",
            settings="WAV · No separate vocal preference",
            prompt="Quiet piano",
            lyrics="[Verse]\nThe hills sing.",
        )
        wavespeed.accept_second_song()
        producer.request_performance()
        wavespeed.deliver_second_song(audio)
        alarms[-1].fire()
        producer.wait_for_saved_take()
        producer.expect_generation_finished()
        producer.expect_run_budget(
            "$1.00", "$0.00", "$0.00", "$0.86", calculated="$0.14"
        )
        producer.request_close_while_busy()
    producer.wait_for_close()
    wavespeed.complete()

    wavespeed.advance(2)
    wavespeed.deliver(audio)
    producer.open_workspace()
    producer.open_source_passage("Titus 1:1-2")
    producer.open_song_passage(1)
    alarms[-1].fire()
    producer.expect_recording_usage(2 * len(WavPackCodec().encode(audio)), 1_000_000)
    producer.open_registered_take(producer.wait_for_only_take())
    producer.audition_open_take(audio)
    wavespeed.complete()


def test_a_full_disk_pauses_automatic_downloads_until_manual_resume(
    producer: PassagesScenario,
    wavespeed: WaveSpeedStudio,
    alarms: list[Alarm],
) -> None:
    inspect_song(producer)
    wavespeed.list_price_estimate()
    wavespeed.accept()
    producer.request_performance()
    producer.reopen_without_disk_space()
    producer.open_source_passage("Titus 1:1")
    producer.arrange_song_passage(1)
    audio = REPEATED_WAV.read_bytes()
    wavespeed.deliver(audio)
    alarms[-1].fire()
    producer.expect_generation_status("disk is full")
    producer.expect_generation_progress("1 recording to retrieve")
    wavespeed.complete()

    wavespeed.advance(30)
    producer.restart()
    alarms[-1].fire()
    producer.open_source_passage("Titus 1:1")
    producer.arrange_song_passage(1)
    producer.expect_generation_progress("1 recording to retrieve")
    wavespeed.complete()
    wavespeed.deliver(audio)
    producer.resume_generation()
    producer.wait_for_saved_take()
    producer.expect_generation_finished()
    wavespeed.complete()


def test_reopening_reviews_the_purchased_original_before_the_producer_visits_the_song(
    producer: PassagesScenario,
    wavespeed: WaveSpeedStudio,
    alarms: list[Alarm],
) -> None:
    producer.listener_hears("The dawn the valley")
    inspect_song(producer)
    producer.review_generated_recordings_automatically()
    wavespeed.list_price_estimate()
    wavespeed.accept()
    producer.request_performance()
    producer.close()

    wavespeed.deliver(REPEATED_WAV.read_bytes())
    producer.open_workspace()
    alarms[-1].fire()
    producer.expect_automatic_review_saved()
    producer.open_source_passage("Titus 1:1")
    producer.open_song_passage(1)
    take = producer.wait_for_only_take()
    producer.open_registered_take(take)
    evidence = producer.audition_saved_omission("lights")

    producer.restart()
    producer.open_source_passage("Titus 1:1")
    producer.open_song_passage(1)
    producer.expect_takes(take)
    producer.open_registered_take(take)
    producer.expect_saved_review(evidence)
    producer.close()
    producer.expect_listens(1)
    wavespeed.complete()


@pytest.mark.parametrize("stop", [False, True], ids=["paused", "stopped"])
def test_intervention_preserves_delivery_and_the_requested_review_after_restart(
    producer: PassagesScenario,
    wavespeed: WaveSpeedStudio,
    alarms: list[Alarm],
    stop: bool,
) -> None:
    producer.listener_hears("The dawn the valley")
    inspect_song(producer)
    producer.allow_attempts_per_song(3)
    producer.save_production_objective(2, automatic_review=True)
    wavespeed.list_price_estimate()
    wavespeed.accept()
    producer.delegate_batch()
    producer.pause_batch()
    if stop:
        producer.stop_batch()
    producer.close()

    wavespeed.deliver(REPEATED_WAV.read_bytes())
    producer.open_workspace()
    alarms[-1].fire()
    producer.expect_automatic_review_saved()
    producer.open_source_passage("Titus 1:1")
    producer.arrange_song_passage(1)
    producer.expect_batch(
        "Batch stopped" if stop else "Batch paused",
        "1 commissioned",
        "1 remaining",
        "2 attempts remaining",
        enabled=False,
    )
    if stop:
        producer.expect_no_batch_controls()
        producer.save_production_objective(2, automatic_review=True)
        producer.expect_batch(
            "0 commissioned", "0 held", "2 remaining", "2 attempts remaining"
        )
    producer.close()
    producer.expect_listens(1)
    wavespeed.complete()


def test_a_lost_delegated_reply_holds_the_last_choice_across_restart(
    producer: PassagesScenario, wavespeed: WaveSpeedStudio
) -> None:
    inspect_song(producer)
    producer.allow_attempts_per_song(3)
    producer.save_production_objective(1, automatic_review=False)
    wavespeed.list_price_estimate()
    with wavespeed.lose_submission_reply() as reply:
        producer.start_delegation()
        reply.wait_for_request()
        with producer.another_session() as other:
            other.open_source_passage("Titus 1:1")
            other.arrange_song_passage(1)
            other.expect_batch(
                "0 commissioned",
                "1 held",
                "0 remaining",
                "awaiting acceptance",
                enabled=False,
            )
    producer.wait_for_generation()
    producer.restart()
    producer.open_source_passage("Titus 1:1")
    producer.arrange_song_passage(1)
    producer.expect_run_budget("$1.00", "$0.00", "$0.07", "$0.93")
    producer.expect_batch(
        "1 held", "2 attempts remaining", "awaiting acceptance", enabled=False
    )
    wavespeed.complete()


def expect_paused_batch_after_loss(
    producer: PassagesScenario, accepted: str, uncertain: str
) -> None:
    producer.select_generation_request(accepted)
    producer.expect_generation_finished()
    producer.expect_generation_progress(
        "$0.07 calculated", "0 of 1 recording saved", "WaveSpeed deleted the prediction"
    )
    producer.select_generation_request(uncertain)
    producer.expect_generation_progress("Acceptance unknown", "$0.07 reserved")
    producer.expect_batch(
        "Batch paused",
        "1 commissioned",
        "1 held",
        "1 remaining",
        "1 attempt remaining",
        enabled=False,
    )


def test_two_batches_share_funds_but_keep_their_own_progress_across_restarts(
    producer: PassagesScenario, wavespeed: WaveSpeedStudio, alarms: list[Alarm]
) -> None:
    producer.listener_hears("The hills sing")
    inspect_song(producer, two_songs=True)
    producer.allow_attempts_per_song(3)
    producer.set_run_cap_cents(21)
    producer.save_production_objective(3, automatic_review=True)
    wavespeed.list_price_estimate()
    wavespeed.accept()
    producer.delegate_batch()
    wavespeed.list_price_estimate()
    with wavespeed.lose_submission_reply() as reply:
        producer.start_next_request()
        reply.wait_for_request()
    producer.wait_for_generation()
    producer.pause_batch()
    producer.expect_batch(
        "Batch paused", "1 commissioned", "1 held", "1 remaining", enabled=False
    )
    wavespeed.complete()

    producer.restart()
    producer.open_source_passage("Titus 1:1-2")
    producer.arrange_song_passage(1)
    accepted, uncertain = producer.generation_requests()
    producer.select_generation_request(accepted)
    producer.expect_generation_progress("$0.07 calculated", "Awaiting results")
    wavespeed.expired_link()
    producer.resume_generation()
    producer.expect_generation_progress("1 recording to retrieve")
    wavespeed.advance(2)
    wavespeed.deleted()
    producer.resume_generation()
    producer.expect_run_budget("$0.21", "$0.00", "$0.07", "$0.07", calculated="$0.07")
    expect_paused_batch_after_loss(producer, accepted, uncertain)
    wavespeed.complete()

    direct_second_song(producer)
    producer.preview_arrangement()
    producer.approve_arrangement()
    producer.save_production_objective(2, automatic_review=True)
    producer.expect_batch(
        "0 commissioned",
        "0 held",
        "2 remaining",
        "3 attempts remaining",
        "$0.07 available",
    )
    wavespeed.accept_second_song()
    producer.delegate_batch()
    producer.expect_batch(
        "1 commissioned", "1 remaining", "Insufficient run budget", enabled=False
    )
    wavespeed.complete()

    producer.restart()
    wavespeed.deliver_second_song(REPEATED_WAV.read_bytes())
    alarms[-1].fire()
    producer.expect_automatic_review_saved()
    producer.open_source_passage("Titus 1:1-2")
    producer.arrange_song_passage(1)
    producer.expect_run_budget("$0.21", "$0.00", "$0.07", "$0.00", calculated="$0.14")
    assert producer.generation_requests() == (accepted, uncertain)
    expect_paused_batch_after_loss(producer, accepted, uncertain)

    producer.back_to_song_passages()
    producer.arrange_song_passage(2)
    producer.expect_run_budget("$0.21", "$0.00", "$0.07", "$0.00", calculated="$0.14")
    assert producer.only_generation_operation() not in (accepted, uncertain)
    producer.expect_generation_progress("$0.07 calculated", "1 of 1 recording saved")
    producer.expect_generation_finished()
    producer.expect_batch(
        "1 commissioned",
        "0 held",
        "1 remaining",
        "2 attempts remaining",
        "Insufficient run budget",
        enabled=False,
    )
    producer.back_to_song_passages()
    producer.open_song_passage(2)
    producer.open_registered_take(producer.wait_for_only_take())
    producer.expect_saved_matching_review()
    producer.expect_screening(
        "Listener: Recorded listener · full mix",
        "Observed words: The hills sing",
        "Current rubric · Built-in screening · revision 1",
        "Screening leaves eligibility and ranking open.",
        "Transcript · Agrees · The reported words match the arrangement.",
        "Memorization · Unassessed · A transcript cannot tell us what a learner will repeat.",
        "Pronunciation · Unassessed · Spelling can hide a mispronounced syllable.",
        "Musical quality · Unassessed · A transcript leaves out melody and delivery.",
    )
    producer.close()
    producer.expect_listens(1)
    wavespeed.complete()
