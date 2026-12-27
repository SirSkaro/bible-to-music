"""Offline WaveSpeed generation through the workspace, including recovery after restart."""

from collections.abc import Callable, Iterator
from contextlib import closing
from functools import partial
from pathlib import Path

import pytest

from bible_music.credential_adapter.credentials import SystemCredentials
from bible_music.main.desktop import create_workspace_window
from bible_music.storage_adapter.sqlite import connect
from tests.fixtures.wavespeed import WaveSpeedStudio

from .conftest import REPEATED_WAV, LocalKeychain
from .passages_scenario import PassagesScenario
from .qt_passages_driver import QtPassagesDriver

pytestmark = [pytest.mark.acceptance, pytest.mark.functional, pytest.mark.q2]


@pytest.fixture
def wavespeed(local_keys: LocalKeychain) -> WaveSpeedStudio:
    return WaveSpeedStudio(SystemCredentials(lambda: local_keys))


@pytest.fixture
def producer(
    review_database: Path,
    qt_wait: Callable[[Callable[[], bool]], bool],
    monkeypatch: pytest.MonkeyPatch,
    wavespeed: WaveSpeedStudio,
) -> Iterator[PassagesScenario]:
    create = partial(create_workspace_window, wavespeed_service=wavespeed.service)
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


def inspect_song(producer: PassagesScenario) -> None:
    producer.open_workspace()
    producer.choose_generator("WaveSpeed · Mureka O2")
    producer.start_passage(
        "Studio edition 2026", "Titus 1:1", "1 The dawn lights the valley"
    )
    producer.allow_any_word()
    producer.preview_passage()
    producer.save_passage()
    producer.arrange_song_passage(1)
    producer.fix_structure("Verse only")
    producer.fix_prompt("Bright acoustic folk")
    producer.preview_arrangement()
    producer.approve_arrangement()
    producer.allow_attempts_per_song(1)
    producer.set_run_cap_cents(100)
    inspect_estimate(producer, "$0.07")


def test_a_changed_estimate_needs_fresh_consent_and_a_receipt_is_optional(
    producer: PassagesScenario, wavespeed: WaveSpeedStudio, local_keys: LocalKeychain
) -> None:
    audio = REPEATED_WAV.read_bytes()
    inspect_song(producer)
    assert "wavespeed" not in local_keys.lookups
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

    with closing(QtPassagesDriver(review_database, qt_wait, monkeypatch)) as offline:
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
