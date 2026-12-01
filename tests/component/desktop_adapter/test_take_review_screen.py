from collections.abc import Iterator
from dataclasses import dataclass, replace
from pathlib import Path
from unittest.mock import Mock

import pytest
from PySide6.QtWidgets import (
    QApplication,
    QLabel,
    QLineEdit,
    QPlainTextEdit,
    QPushButton,
)

from bible_music.app.take_review.commands import SaveTakeReviewCommand
from bible_music.app.take_review.errors import TakeReviewStorageError
from bible_music.app.take_review.ports.inbound import (
    AssessTakePort,
    GetSavedTakeReviewPort,
    SaveTakeReviewPort,
)
from bible_music.app.take_review.queries import AssessTakeQuery, GetSavedTakeReviewQuery
from bible_music.app.take_review.views import (
    AuditionWindowView,
    EvidenceSourceView,
    FindingView,
    ReviewOutcomeView,
    TakeReviewView,
    TimingPrecisionView,
)
from bible_music.desktop_adapter.playback import AudioPlayback
from bible_music.desktop_adapter.take_review import TakeReviewWindow
from bible_music.domain.take import AudioRevisionRef
from bible_music.domain.take_review import EvidenceSource, ListenerObservation

pytestmark = [pytest.mark.component, pytest.mark.q2]
WAV = Path("/replay/take.wav")
WINDOW = AuditionWindowView(220, 1100, TimingPrecisionView.INFERRED)
REVISION = AudioRevisionRef("take-id", "audio-revision")
OBSERVATION = ListenerObservation(REVISION, "listener", EvidenceSource.FULL_MIX, ())
ASSESS = AssessTakeQuery("review-id", REVISION, OBSERVATION)
REVIEW = TakeReviewView(
    ASSESS.review_id,
    REVISION.take_id,
    REVISION.revision,
    "arrangement-id",
    "arrangement-revision",
    "listener",
    EvidenceSourceView.FULL_MIX,
    (),
    ReviewOutcomeView.OMISSION,
    (FindingView("with", 12, 0, WINDOW),),
)


@dataclass(frozen=True)
class Screen:
    window: TakeReviewWindow
    assess: Mock
    save: Mock
    get_saved: Mock
    audio_file: Mock
    playback: Mock

    def button(self, name: str) -> QPushButton:
        return self.window.findChild(QPushButton, name)

    def saved_id(self) -> QLineEdit:
        return self.window.findChild(QLineEdit, "savedReviewId")

    def evidence(self) -> QPlainTextEdit:
        return self.window.findChild(QPlainTextEdit, "reviewEvidence")

    def status(self) -> str:
        return self.window.findChild(QLabel, "reviewStatus").text()


@pytest.fixture
def screen(qt_app: QApplication) -> Iterator[Screen]:
    assess = Mock(spec_set=AssessTakePort, return_value=REVIEW)
    save = Mock(spec_set=SaveTakeReviewPort, return_value=REVIEW)
    get_saved = Mock(spec_set=GetSavedTakeReviewPort, return_value=REVIEW)
    audio_file = Mock(return_value=WAV)
    playback = Mock(spec_set=AudioPlayback)
    window = TakeReviewWindow(assess, save, get_saved, ASSESS, audio_file, playback)
    try:
        yield Screen(window, assess, save, get_saved, audio_file, playback)
    finally:
        window.close()


def test_producer_auditions_the_finding_on_the_exact_audio_revision(
    screen: Screen,
) -> None:
    assert not screen.button("playFinding").isEnabled()
    screen.button("assessReplay").click()
    screen.button("playFinding").click()

    screen.assess.assert_called_once_with(ASSESS)
    screen.audio_file.assert_called_with(REVISION.take_id, REVISION.revision)
    screen.playback.play.assert_called_once_with(WAV, WINDOW)
    assert "220–1100 ms (inferred)" in screen.evidence().toPlainText()
    assert screen.evidence().isReadOnly()


def test_producer_can_play_full_take_even_with_an_audition_window(
    screen: Screen,
) -> None:
    screen.button("assessReplay").click()
    screen.button("playTake").click()

    screen.playback.play.assert_called_once_with(WAV, None)


def test_producer_plays_and_stops_the_whole_take_without_finding_timing(
    screen: Screen,
) -> None:
    screen.assess.return_value = replace(
        REVIEW, findings=(FindingView("with", 12, 0, None),)
    )
    assert not screen.button("playTake").isEnabled()
    assert not screen.button("stopPlayback").isEnabled()

    screen.button("assessReplay").click()
    screen.button("playTake").click()
    screen.playback.stop.reset_mock()
    screen.button("stopPlayback").click()

    screen.playback.play.assert_called_once_with(WAV, None)
    screen.playback.stop.assert_called_once_with()
    assert not screen.button("playFinding").isEnabled()
    assert "timing unavailable" in screen.evidence().toPlainText()


def test_producer_can_save_the_evidence_from_the_current_replay(screen: Screen) -> None:
    assert not screen.button("saveReview").isEnabled()
    screen.button("assessReplay").click()
    screen.button("saveReview").click()

    screen.save.assert_called_once_with(
        SaveTakeReviewCommand("review-id", REVISION, OBSERVATION)
    )
    assert screen.status() == "Review saved."
    assert not screen.button("saveReview").isEnabled()


def test_producer_can_audition_a_saved_review_with_its_wav(screen: Screen) -> None:
    screen.saved_id().setText(" review-id ")
    screen.button("openSavedReview").click()
    screen.button("playFinding").click()

    screen.get_saved.assert_called_once_with(GetSavedTakeReviewQuery("review-id"))
    screen.playback.play.assert_called_once_with(WAV, WINDOW)
    assert screen.status() == "Saved review opened."
    assert not screen.button("saveReview").isEnabled()


def test_blank_saved_review_id_prompts_for_an_identity(screen: Screen) -> None:
    screen.saved_id().setText(" ")
    screen.button("openSavedReview").click()

    assert screen.status() == "Enter a saved review ID."
    screen.get_saved.assert_not_called()


def test_review_shows_a_save_failure_and_leaves_the_assessment_available(
    screen: Screen,
) -> None:
    screen.save.side_effect = TakeReviewStorageError("Could not save this review.")
    screen.button("assessReplay").click()
    screen.button("saveReview").click()

    assert screen.status() == "Could not save this review."
    assert "Missing word: with" in screen.evidence().toPlainText()
    assert screen.button("saveReview").isEnabled()


def test_audition_is_disabled_if_the_exact_wav_disappears(screen: Screen) -> None:
    screen.button("assessReplay").click()
    screen.audio_file.return_value = None
    screen.button("playFinding").click()

    screen.playback.play.assert_not_called()
    assert not screen.button("playTake").isEnabled()
    assert not screen.button("playFinding").isEnabled()
    assert screen.status() == "WAV unavailable for this audio revision."
    assert "Missing word: with" in screen.evidence().toPlainText()


def test_screen_reports_media_failure(screen: Screen) -> None:
    screen.playback.on_error.call_args.args[0]("Could not decode WAV.")

    assert screen.status() == "Could not decode WAV."
    assert screen.window.findChild(QLabel, "reviewStatus").wordWrap()
