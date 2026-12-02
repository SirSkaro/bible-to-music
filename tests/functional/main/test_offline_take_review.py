from collections.abc import Callable
from hashlib import sha256
from pathlib import Path
from shutil import copytree

import pytest
from PySide6.QtWidgets import (
    QFileDialog,
    QLabel,
    QLineEdit,
    QPlainTextEdit,
    QPushButton,
    QWidget,
)

from bible_music.main.desktop import create_review_window

pytestmark = [pytest.mark.functional, pytest.mark.q2]
REPLAYS = Path(__file__).parent / "replays"


@pytest.fixture
def click_and_wait(
    qt_wait: Callable[[Callable[[], bool]], bool],
) -> Callable[[QWidget, str, str], None]:
    def click(window: QWidget, action: str, text: str) -> None:
        status = window.findChild(QLabel, "reviewStatus")
        window.findChild(QPushButton, action).click()
        assert qt_wait(lambda: text in status.text()), status.text()

    return click


def test_producer_saves_and_reopens_an_omission_with_an_authorized_chorus_repeat(
    click_and_wait: Callable[[QWidget, str, str], None],
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    bundle = copytree(REPLAYS / "repeated-chorus", tmp_path / "replay")
    database = tmp_path / "reviews.sqlite"
    window = create_review_window(database, replay_path=bundle / "replay.json")
    try:
        click_and_wait(window, "assessReplay", "Replay assessed.")
        evidence = window.findChild(QPlainTextEdit, "reviewEvidence").toPlainText()
        audio_revision = sha256((bundle / "take.wav").read_bytes()).hexdigest()
        assert f"Audio revision: {audio_revision}" in evidence
        assert "Arrangement: repeated-chorus (revision 1)" in evidence
        assert "Missing word: with" in evidence
        assert "220–1100 ms (inferred)" in evidence
        assert evidence.index("220–1100 ms (inferred)") < evidence.index(
            "Audio revision:"
        )
        assert "Observed words: we sing joy give thanks give thanks" in evidence
        assert window.findChild(QPushButton, "playFinding").isEnabled()
        click_and_wait(window, "saveReview", "Review saved.")
    finally:
        window.close()

    moved_wav = (bundle / "take.wav").rename(tmp_path / "relocated.wav")
    choices = iter((REPLAYS / "terminal-chorus" / "take.wav", moved_wav))

    def locate_wav(*args: object) -> tuple[str, str]:
        return str(next(choices)), ""

    monkeypatch.setattr(QFileDialog, "getOpenFileName", locate_wav)
    reopened = create_review_window(database)
    try:
        reopened.findChild(QLineEdit, "savedReviewId").setText("review-repeat")
        click_and_wait(reopened, "openSavedReview", "Saved review opened.")
        assert (
            reopened.findChild(QPlainTextEdit, "reviewEvidence").toPlainText()
            == evidence
        )
        assert not reopened.findChild(QPushButton, "playFinding").isEnabled()
        assert "WAV unavailable" in reopened.findChild(QLabel, "reviewStatus").text()

        click_and_wait(reopened, "locateWav", "does not match")
        assert not reopened.findChild(QPushButton, "playFinding").isEnabled()

        click_and_wait(reopened, "locateWav", "WAV located.")
        assert reopened.findChild(QPushButton, "playFinding").isEnabled()
        assert (
            reopened.findChild(QPlainTextEdit, "reviewEvidence").toPlainText()
            == evidence
        )
    finally:
        reopened.close()


def test_producer_can_switch_to_a_take_with_a_single_terminal_chorus(
    click_and_wait: Callable[[QWidget, str, str], None],
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def choose_terminal_replay(*args: object) -> tuple[str, str]:
        return str(REPLAYS / "terminal-chorus" / "replay.json"), ""

    monkeypatch.setattr(QFileDialog, "getOpenFileName", choose_terminal_replay)
    window = create_review_window(
        tmp_path / "reviews.sqlite",
        replay_path=REPLAYS / "repeated-chorus" / "replay.json",
    )
    try:
        click_and_wait(window, "assessReplay", "Replay assessed.")
        assert (
            "Outcome: Omitted word"
            in window.findChild(QPlainTextEdit, "reviewEvidence").toPlainText()
        )

        click_and_wait(window, "openReplay", "Replay assessed.")
        evidence = window.findChild(QPlainTextEdit, "reviewEvidence").toPlainText()
        assert "Observed words: we sing with joy give thanks" in evidence
        assert "Outcome: Matches arrangement" in evidence
        assert "Missing word" not in evidence
        assert window.findChild(QPushButton, "playTake").isEnabled()
        assert not window.findChild(QPushButton, "playFinding").isEnabled()
    finally:
        window.close()
