from hashlib import sha256
from pathlib import Path

import pytest
from PySide6.QtWidgets import (
    QApplication,
    QLabel,
    QLineEdit,
    QPlainTextEdit,
    QPushButton,
)

from bible_music.main.desktop import create_review_window

pytestmark = [pytest.mark.functional, pytest.mark.q2]
REPLAYS = Path(__file__).parent / "replays"


def test_producer_saves_and_reopens_an_omission_with_an_authorized_chorus_repeat(
    qt_app: QApplication, tmp_path: Path
) -> None:
    bundle = REPLAYS / "repeated-chorus"
    database = tmp_path / "reviews.sqlite"
    window = create_review_window(database, replay_path=bundle / "replay.json")
    try:
        window.findChild(QPushButton, "assessReplay").click()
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
        window.findChild(QPushButton, "saveReview").click()
    finally:
        window.close()

    reopened = create_review_window(database)
    try:
        reopened.findChild(QLineEdit, "savedReviewId").setText("review-repeat")
        reopened.findChild(QPushButton, "openSavedReview").click()
        assert (
            reopened.findChild(QPlainTextEdit, "reviewEvidence").toPlainText()
            == evidence
        )
        assert not reopened.findChild(QPushButton, "playFinding").isEnabled()
        assert "WAV unavailable" in reopened.findChild(QLabel, "reviewStatus").text()
    finally:
        reopened.close()


def test_producer_can_audition_a_take_with_a_single_terminal_chorus(
    qt_app: QApplication, tmp_path: Path
) -> None:
    window = create_review_window(
        tmp_path / "reviews.sqlite",
        replay_path=REPLAYS / "terminal-chorus" / "replay.json",
    )
    try:
        window.findChild(QPushButton, "assessReplay").click()
        evidence = window.findChild(QPlainTextEdit, "reviewEvidence").toPlainText()
        assert "Observed words: we sing with joy give thanks" in evidence
        assert "Outcome: Matches arrangement" in evidence
        assert "Missing word" not in evidence
        assert window.findChild(QPushButton, "playTake").isEnabled()
        assert not window.findChild(QPushButton, "playFinding").isEnabled()
    finally:
        window.close()
