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
    producer.open_review_from_history(outcome="Omitted lyrics")
    producer.expect_single_omission("with", inferred_window_ms=(220, 1100))
    producer.play_audition_window()


def test_producer_sees_dated_reviews_newest_first_after_saving_and_reopening(
    producer: TakeReviewScenario, saved_omission: str
) -> None:
    producer.open_take("repeated-chorus")
    earlier = producer.review_selected_take()
    newest = producer.review_selected_take()
    producer.expect_review_history((newest, earlier, saved_omission))

    producer.restart()
    producer.open_take("repeated-chorus")
    producer.expect_review_history((newest, earlier, saved_omission))
    producer.open_review_from_history(outcome="Omitted lyrics", review_id=newest)
    assert f"Review: {newest}" in producer.review_evidence().splitlines()
    producer.play_audition_window()


@pytest.mark.usefixtures("registered_choruses")
def test_producer_returns_to_an_audition_on_the_same_wav(
    producer: TakeReviewScenario,
) -> None:
    producer.open_take("repeated-chorus")
    review_id = producer.review_selected_take()

    producer.expect_revisions(
        take_id="repeated-chorus",
        audio_revision="original",
        arrangement_id="repeated-chorus",
        arrangement_revision="1",
    )
    producer.expect_observed_words("we sing joy give thanks give thanks")
    producer.expect_single_omission("with", inferred_window_ms=(220, 1100))
    producer.expect_audition_window(available=True)
    evidence = producer.review_evidence()
    assert "Transcript · Differs · The listener left out arranged words." in evidence
    assert "Check whether the singer or the listener skipped the words." in evidence

    producer.restart()
    producer.open_saved_review(review_id)
    producer.expect_audition_window(available=True)
    assert producer.review_evidence() == evidence
    producer.play_audition_window()


@pytest.mark.usefixtures("damaged_audio")
def test_producer_can_read_saved_evidence_when_audio_is_unavailable(
    producer: TakeReviewScenario, saved_omission: str
) -> None:
    producer.open_saved_review(saved_omission)
    producer.expect_observed_words("we sing joy give thanks give thanks")
    producer.expect_single_omission("with", inferred_window_ms=(220, 1100))
    producer.expect_wav_unavailable()
    producer.expect_audition_window(available=False)


def test_producer_can_audition_and_export_a_saved_review_from_the_workspace_database(
    producer: TakeReviewScenario,
    saved_omission: str,
    repeated_chorus_wav: bytes,
    tmp_path: Path,
) -> None:
    producer.open_saved_review(saved_omission)
    evidence = producer.review_evidence()

    producer.move_workspace(tmp_path / "moved-workspace")
    producer.open_saved_review(saved_omission)

    assert producer.review_evidence() == evidence
    producer.expect_single_omission("with", inferred_window_ms=(220, 1100))
    producer.play_audition_window()
    destination = tmp_path / "reviewed-take.wav"
    producer.export_wav(destination)
    assert destination.read_bytes() == repeated_chorus_wav


def test_producer_auditions_wrong_and_extra_lyrics_and_reopens_the_review(
    producer_reviewing_wrong_and_extra_lyrics: TakeReviewScenario,
    repeated_chorus_wav: bytes,
    tmp_path: Path,
) -> None:
    producer = producer_reviewing_wrong_and_extra_lyrics
    producer.open_take("repeated-chorus")
    producer.expect_repeated_lyrics("give thanks")
    review_id = producer.review_selected_take()

    producer.expect_finding_count(2)
    producer.select_lyric_finding(
        1,
        kind="Substituted lyrics",
        expected_lyrics="with",
        heard_lyrics="in",
        approximate_window_ms=(570, 760),
    )
    substitution = producer.review_evidence()
    producer.play_audition_window()
    producer.select_lyric_finding(
        2,
        kind="Extra lyrics",
        expected_lyrics="None",
        heard_lyrics="lift your voice",
        approximate_window_ms=(1500, 1910),
    )
    extra_lyrics = producer.review_evidence()
    producer.play_audition_window()

    producer.restart()
    producer.open_saved_review(review_id)
    producer.expect_revisions(
        take_id="repeated-chorus",
        audio_revision="original",
        arrangement_id="repeated-chorus",
        arrangement_revision="1",
    )
    producer.expect_finding_count(2)
    assert producer.review_evidence() == substitution
    producer.select_lyric_finding(
        2,
        kind="Extra lyrics",
        expected_lyrics="None",
        heard_lyrics="lift your voice",
        approximate_window_ms=(1500, 1910),
    )
    assert producer.review_evidence() == extra_lyrics
    producer.play_audition_window()
    destination = tmp_path / "reviewed-lyrics.wav"
    producer.export_wav(destination)
    assert destination.read_bytes() == repeated_chorus_wav


def test_producer_auditions_a_substitution_beside_an_unresolved_lyric_difference(
    producer_reviewing_ambiguous_lyrics: TakeReviewScenario,
) -> None:
    producer = producer_reviewing_ambiguous_lyrics
    producer.open_take("repeated-chorus")
    review_id = producer.review_selected_take()

    producer.expect_review_outcome("Inconclusive")
    producer.expect_finding_count(2)
    producer.select_lyric_finding(
        1,
        kind="Substituted lyrics",
        expected_lyrics="with",
        heard_lyrics="in",
        approximate_window_ms=(570, 760),
    )
    substitution = producer.review_evidence()
    producer.play_audition_window()
    producer.select_lyric_finding(
        2,
        kind="Unresolved lyric difference",
        expected_lyrics="joy joy",
        heard_lyrics="joy",
        approximate_window_ms=None,
    )
    unresolved = producer.review_evidence()
    producer.expect_audition_window(available=False)

    producer.restart()
    producer.open_saved_review(review_id)
    producer.expect_finding_count(2)
    assert producer.review_evidence() == substitution
    producer.select_lyric_finding(
        2,
        kind="Unresolved lyric difference",
        expected_lyrics="joy joy",
        heard_lyrics="joy",
        approximate_window_ms=None,
    )
    assert producer.review_evidence() == unresolved
    producer.expect_audition_window(available=False)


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


@pytest.mark.usefixtures("registered_take_with_multiple_omissions")
def test_producer_auditions_each_omission_and_reopens_the_review(
    producer: TakeReviewScenario,
    repeated_chorus_wav: bytes,
    tmp_path: Path,
) -> None:
    producer.open_take("multiple-omissions")
    producer.expect_repeated_lyrics("give thanks")
    review_id = producer.review_selected_take()

    producer.expect_omissions_in_order("will", "with great")
    producer.select_omission("with great")
    producer.expect_inferred_audition_window(220, 1100)
    producer.play_audition_window()
    producer.select_omission("will")
    producer.expect_inferred_audition_window(20, 560)
    producer.play_audition_window()

    producer.restart()
    producer.open_saved_review(review_id)
    producer.expect_revisions(
        take_id="multiple-omissions",
        audio_revision="original",
        arrangement_id="multiple-omissions",
        arrangement_revision="1",
    )
    producer.expect_omissions_in_order("will", "with great")
    producer.expect_inferred_audition_window(20, 560)
    producer.select_omission("with great")
    producer.expect_inferred_audition_window(220, 1100)
    producer.play_audition_window()
    destination = tmp_path / "auditioned.wav"
    producer.export_wav(destination)
    assert destination.read_bytes() == repeated_chorus_wav
