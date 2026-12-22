"""Offline fal generation through the workspace, including recovery after restart."""

from collections.abc import Callable, Iterator
from contextlib import closing
from functools import partial
from pathlib import Path

import pytest

from bible_music.credential_adapter.credentials import SystemCredentials
from bible_music.main.desktop import create_workspace_window
from tests.fixtures.fal import FalStudio

from .conftest import REPEATED_WAV, LocalKeychain
from .passages_scenario import PassagesScenario
from .qt_passages_driver import QtPassagesDriver

pytestmark = [pytest.mark.acceptance, pytest.mark.functional, pytest.mark.q2]


@pytest.fixture
def fal(local_keys: LocalKeychain) -> FalStudio:
    return FalStudio(SystemCredentials(lambda: local_keys))


@pytest.fixture
def producer(
    review_database: Path,
    qt_wait: Callable[[Callable[[], bool]], bool],
    monkeypatch: pytest.MonkeyPatch,
    fal: FalStudio,
) -> Iterator[PassagesScenario]:
    create = partial(create_workspace_window, fal_service=fal.service)
    with closing(
        QtPassagesDriver(review_database, qt_wait, monkeypatch, create)
    ) as driver:
        yield driver


def inspect_song(producer: PassagesScenario) -> None:
    producer.open_workspace()
    producer.choose_generator("fal · Mureka O2")
    producer.start_passage("Studio edition 2026", "Titus 1:1", "1 Begin again today.")
    producer.preview_passage()
    producer.save_passage()
    producer.arrange_song_passage(1)
    producer.fix_structure("Verse only")
    producer.fix_prompt("Muted brass")
    producer.preview_arrangement()
    producer.approve_arrangement()
    producer.allow_attempts_per_song(1)
    producer.set_run_cap_cents(100)
    producer.inspect_estimate("$0.045")


def test_a_changed_estimate_needs_fresh_consent_and_a_receipt_is_optional(
    producer: PassagesScenario, fal: FalStudio, local_keys: LocalKeychain
) -> None:
    audio = REPEATED_WAV.read_bytes()
    inspect_song(producer)
    assert "fal" not in local_keys.lookups
    fal.complete()

    fal.incomplete_estimate()
    producer.request_performance()
    producer.expect_generation_status("Price check unavailable")
    fal.complete()

    producer.inspect_estimate("$0.045")
    fal.estimate("0.048000001")
    producer.request_performance()
    producer.expect_generation_status("Price changed")
    fal.complete()

    producer.inspect_estimate("$0.049")
    fal.accept("0.048000001")
    producer.request_performance()
    producer.expect_generation_progress(
        "$0.049 calculated from the estimate", "Awaiting results"
    )
    fal.complete()

    fal.deliver(audio)
    producer.resume_generation()
    take = producer.wait_for_saved_take()
    fal.complete()
    producer.expect_generation_progress(
        "$0.049 calculated from the estimate", "1 of 1 recording saved"
    )
    producer.expect_generation_finished()

    reads = local_keys.reads
    local_keys.locked = True
    producer.restart()
    producer.open_source_passage("Titus 1:1")
    producer.arrange_song_passage(1)
    producer.expect_run_budget("$1.00", "$0.00", "$0.00", "$0.951", calculated="$0.049")
    producer.expect_generation_progress(
        "$0.049 calculated from the estimate", "1 of 1 recording saved"
    )
    producer.expect_generation_finished()
    producer.back_to_song_passages()
    producer.open_song_passage(1)
    producer.open_registered_take(take)
    producer.audition_open_take(audio)
    assert local_keys.reads == reads
    fal.complete()


def test_losing_the_reply_keeps_both_holds_without_buying_another_song(
    producer: PassagesScenario, fal: FalStudio, local_keys: LocalKeychain
) -> None:
    inspect_song(producer)
    with fal.lose_submission_reply() as reply:
        producer.start_generation()
        reply.wait_for_request()
        producer.try_generate_again()
        producer.expect_generation_status("Generating")
        with producer.another_session() as other:
            other.choose_generator("macOS speech")
            other.open_source_passage("Titus 1:1")
            other.arrange_song_passage(1)
            other.expect_no_attempts_left()
            other.expect_run_budget("$1.00", "$0.00", "$0.045", "$0.955")

    producer.wait_for_generation()
    producer.expect_generation_progress("Acceptance unknown", "$0.045 reserved")
    fal.complete()

    producer.restart()
    producer.expect_preference("macOS speech")
    producer.open_source_passage("Titus 1:1")
    producer.arrange_song_passage(1)
    reads = local_keys.reads
    producer.resume_generation()
    producer.expect_generation_status("No usable fal request ID. Do not resubmit.")
    producer.expect_generation_progress("Acceptance unknown", "$0.045 reserved")
    producer.expect_no_attempts_left()
    producer.expect_run_budget("$1.00", "$0.00", "$0.045", "$0.955")
    assert local_keys.reads == reads
    fal.complete()


def test_close_during_an_interrupted_download_then_recover_the_original_once(
    producer: PassagesScenario, fal: FalStudio, local_keys: LocalKeychain
) -> None:
    audio = REPEATED_WAV.read_bytes()
    inspect_song(producer)
    fal.accept("0.045")
    producer.request_performance()
    producer.expect_generation_progress("$0.045 calculated", "Awaiting results")

    with fal.interrupt_download() as reply:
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
    fal.complete()

    producer.open_workspace()
    producer.expect_preference("macOS speech")
    producer.open_source_passage("Titus 1:1")
    producer.arrange_song_passage(1)
    producer.expect_generation_progress(
        "0 of 1 recording saved", "1 recording to retrieve"
    )
    producer.expect_run_budget("$1.00", "$0.00", "$0.00", "$0.955", calculated="$0.045")
    fal.deliver(audio)
    producer.resume_generation()
    take = producer.wait_for_saved_take()
    producer.expect_generation_finished()
    producer.expect_no_attempts_left()
    producer.expect_run_budget("$1.00", "$0.00", "$0.00", "$0.955", calculated="$0.045")
    fal.complete()

    reads = local_keys.reads
    local_keys.locked = True
    producer.restart()
    producer.open_source_passage("Titus 1:1")
    producer.open_song_passage(1)
    producer.open_registered_take(take)
    producer.audition_open_take(audio)
    assert local_keys.reads == reads
    fal.complete()
