from pathlib import Path

import pytest

from .take_review_scenario import TakeReviewScenario

pytestmark = [pytest.mark.acceptance, pytest.mark.functional, pytest.mark.q2]


def test_producer_imports_and_returns_to_an_audition_on_the_same_wav(
    producer: TakeReviewScenario, live_take: Path
) -> None:
    producer.import_take(live_take)
    live_take.unlink()
    producer.restart()
    producer.open_imported_take("repeated-chorus")

    review_id = producer.review_selected_take()

    producer.expect_revisions(
        take_id="repeated-chorus",
        audio_revision="7e050a083c9b5ba155d2826f084f0886ca7f80cb500fcb84aa2cf5b5fc483fc8",
        arrangement_id="repeated-chorus",
        arrangement_revision="1",
    )
    producer.expect_single_omission("with", inferred_window_ms=(220, 1100))
    producer.expect_audition_window(available=True)
    evidence = producer.review_evidence()

    producer.restart()
    producer.open_saved_review(review_id)
    producer.expect_audition_window(available=True)
    assert producer.review_evidence() == evidence
    producer.play_audition_window()


def test_producer_can_reopen_a_review_started_from_a_prepared_take(
    producer: TakeReviewScenario, live_take: Path
) -> None:
    review_id = producer.listen_to_take(live_take)

    producer.expect_single_omission("with", inferred_window_ms=(220, 1100))
    producer.expect_audition_window(available=True)
    evidence = producer.review_evidence()
    producer.restart()
    producer.open_saved_review(review_id)
    assert producer.review_evidence() == evidence


def test_producer_recovers_a_saved_review_after_restart(
    producer: TakeReviewScenario, omission_replay: Path
) -> None:
    producer.assess_startup_replay(omission_replay)
    original_evidence = producer.review_evidence()

    producer.save_review()
    producer.restart()
    producer.open_saved_review("review-repeat")

    assert producer.review_evidence() == original_evidence
    producer.expect_revisions(
        take_id="repeated-chorus",
        audio_revision="7e050a083c9b5ba155d2826f084f0886ca7f80cb500fcb84aa2cf5b5fc483fc8",
        arrangement_id="repeated-chorus",
        arrangement_revision="1",
    )
    producer.expect_observed_words("we sing joy give thanks give thanks")
    producer.expect_single_omission("with", inferred_window_ms=(220, 1100))


def test_producer_can_audition_a_review_after_its_wav_moves(
    producer: TakeReviewScenario, saved_omission: str, relocated_wav: Path
) -> None:
    producer.open_saved_review(saved_omission)
    producer.expect_wav_unavailable()
    producer.expect_audition_window(available=False)
    original_evidence = producer.review_evidence()

    producer.locate_wav(relocated_wav)

    producer.expect_audition_window(available=True)
    assert producer.review_evidence() == original_evidence


def test_producer_cannot_save_edited_lyrics_over_the_same_review(
    producer: TakeReviewScenario, omission_replay: Path, replay_with_edited_lyrics: Path
) -> None:
    producer.open_replay(omission_replay)
    producer.save_review()
    producer.restart()

    producer.open_replay(replay_with_edited_lyrics)
    producer.expect_save_conflict("different arrangement content")

    producer.open_saved_review("review-repeat")
    producer.expect_single_omission("with", inferred_window_ms=(220, 1100))


def test_producer_can_switch_from_an_omission_to_a_matching_terminal_chorus(
    producer: TakeReviewScenario, omission_replay: Path, terminal_chorus_replay: Path
) -> None:
    producer.open_replay(omission_replay)
    producer.expect_audition_window(available=True)

    producer.open_replay(terminal_chorus_replay)

    producer.expect_observed_words("we sing with joy give thanks")
    producer.expect_review_matches_arrangement()
    producer.expect_whole_take_playback_available()
    producer.expect_audition_window(available=False)
