from pathlib import Path

import pytest

from .take_review_scenario import TakeReviewScenario

pytestmark = [pytest.mark.acceptance, pytest.mark.functional, pytest.mark.q2]


def test_producer_browses_a_song_passage_and_auditions_a_saved_review(
    producer_with_review_history: TakeReviewScenario,
) -> None:
    producer = producer_with_review_history
    producer.browse_song_passage(takes=("repeated-chorus", "terminal-chorus"))
    producer.open_browsed_take("repeated-chorus")
    producer.expect_repeated_lyrics("give thanks")
    producer.open_review_from_history(outcome="Omitted word")
    producer.expect_single_omission("with", inferred_window_ms=(220, 1100))
    producer.play_audition_window()


@pytest.mark.usefixtures("registered_choruses")
def test_producer_returns_to_an_audition_on_the_same_wav(
    producer: TakeReviewScenario,
) -> None:
    producer.open_take("repeated-chorus")
    review_id = producer.review_selected_take()

    producer.expect_revisions(
        take_id="repeated-chorus",
        audio_revision="7e050a083c9b5ba155d2826f084f0886ca7f80cb500fcb84aa2cf5b5fc483fc8",
        arrangement_id="repeated-chorus",
        arrangement_revision="1",
    )
    producer.expect_observed_words("we sing joy give thanks give thanks")
    producer.expect_single_omission("with", inferred_window_ms=(220, 1100))
    producer.expect_audition_window(available=True)
    evidence = producer.review_evidence()

    producer.restart()
    producer.open_saved_review(review_id)
    producer.expect_audition_window(available=True)
    assert producer.review_evidence() == evidence
    producer.play_audition_window()


def test_producer_can_audition_a_review_after_its_wav_moves(
    producer: TakeReviewScenario, saved_omission: str, relocated_wav: Path
) -> None:
    producer.open_saved_review(saved_omission)
    producer.expect_observed_words("we sing joy give thanks give thanks")
    producer.expect_single_omission("with", inferred_window_ms=(220, 1100))
    producer.expect_wav_unavailable()
    producer.expect_audition_window(available=False)
    original_evidence = producer.review_evidence()

    producer.locate_wav(relocated_wav)

    producer.expect_audition_window(available=True)
    assert producer.review_evidence() == original_evidence


@pytest.mark.usefixtures("managed_wav")
def test_producer_can_audition_a_saved_review_after_moving_the_workspace(
    producer: TakeReviewScenario, saved_omission: str, tmp_path: Path
) -> None:
    producer.open_saved_review(saved_omission)
    evidence = producer.review_evidence()

    producer.move_workspace(tmp_path / "moved-workspace")
    producer.open_saved_review(saved_omission)

    assert producer.review_evidence() == evidence
    producer.expect_single_omission("with", inferred_window_ms=(220, 1100))
    producer.play_audition_window()


@pytest.mark.usefixtures("managed_wav")
def test_producer_exports_the_exact_wav_from_a_saved_review(
    producer: TakeReviewScenario,
    saved_omission: str,
    repeated_chorus_wav: bytes,
    tmp_path: Path,
) -> None:
    producer.open_saved_review(saved_omission)
    destination = tmp_path / "reviewed-take.wav"

    producer.export_wav(destination)

    assert destination.read_bytes() == repeated_chorus_wav


@pytest.mark.usefixtures("registered_choruses")
def test_producer_can_switch_from_an_omission_to_a_matching_terminal_chorus(
    producer: TakeReviewScenario,
) -> None:
    producer.open_take("repeated-chorus")
    producer.review_selected_take()
    producer.expect_audition_window(available=True)

    producer.open_take("terminal-chorus")
    producer.review_selected_take()

    producer.expect_observed_words("we sing with joy give thanks")
    producer.expect_review_matches_arrangement()
    producer.expect_whole_take_playback_available()
    producer.expect_audition_window(available=False)
