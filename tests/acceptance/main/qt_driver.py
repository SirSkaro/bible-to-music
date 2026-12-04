from collections.abc import Callable
from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QLabel, QLineEdit, QPlainTextEdit, QPushButton

from bible_music.main.desktop import create_review_window


class QtTakeReviewDriver:
    def __init__(
        self, database: Path, wait_until: Callable[[Callable[[], bool]], bool]
    ) -> None:
        self._database = database
        self._wait_until = wait_until
        self._evidence: list[str] = []

    def open_saved_review(self, review_id: str) -> None:
        window = create_review_window(self._database)
        try:
            window.show()
            QTest.keyClicks(window.findChild(QLineEdit, "savedReviewId"), review_id)
            open_review = window.findChild(QPushButton, "openSavedReview")
            QTest.mouseClick(open_review, Qt.MouseButton.LeftButton)

            status = window.findChild(QLabel, "reviewStatus")
            assert self._wait_until(open_review.isEnabled), status.text()
            evidence = window.findChild(QPlainTextEdit, "reviewEvidence").toPlainText()
            assert evidence, status.text()
            self._evidence = evidence.splitlines()
        finally:
            window.close()

    def expect_revisions(
        self,
        *,
        take_id: str,
        audio_revision: str,
        arrangement_id: str,
        arrangement_revision: str,
    ) -> None:
        assert f"Take: {take_id}" in self._evidence, self._evidence
        assert f"Audio revision: {audio_revision}" in self._evidence, self._evidence
        arrangement = f"Arrangement: {arrangement_id} (revision {arrangement_revision})"
        assert arrangement in self._evidence, self._evidence

    def expect_observed_words(self, words: str) -> None:
        assert f"Observed words: {words}" in self._evidence, self._evidence

    def expect_single_omission(
        self, word: str, *, inferred_window_ms: tuple[int, int]
    ) -> None:
        findings = [
            line
            for line in self._evidence
            if line.startswith(("Missing word:", "Audition window:"))
        ]
        start_ms, end_ms = inferred_window_ms
        assert findings == [
            f"Missing word: {word}",
            f"Audition window: {start_ms}–{end_ms} ms (inferred)",
        ], findings
