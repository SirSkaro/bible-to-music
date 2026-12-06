from collections.abc import Callable
from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import (
    QFileDialog,
    QLabel,
    QLineEdit,
    QPlainTextEdit,
    QPushButton,
    QWidget,
)
from pytest import MonkeyPatch

from bible_music.app.take_review.ports.outbound import BlindListener
from bible_music.main.desktop import create_review_window


class QtTakeReviewDriver:
    def __init__(
        self,
        database: Path,
        wait_until: Callable[[Callable[[], bool]], bool],
        monkeypatch: MonkeyPatch,
        listener: BlindListener,
    ) -> None:
        self._database = database
        self._wait_until = wait_until
        self._monkeypatch = monkeypatch
        self._listener = listener
        self._window: QWidget | None = None

    def _review_window(self, *, replay_path: Path | None = None) -> QWidget:
        if self._window is None:
            self._window = create_review_window(
                self._database, replay_path=replay_path, listener=self._listener
            )
            self._window.show()
        return self._window

    def close(self) -> None:
        window = self._window
        if window is not None:
            if not window.close():
                assert self._wait_until(lambda: not window.isVisible()), self._status()
            self._window = None

    def restart(self) -> None:
        self.close()
        self._review_window()

    def _button(self, name: str) -> QPushButton:
        return self._review_window().findChild(QPushButton, name)

    def _status(self) -> str:
        return self._review_window().findChild(QLabel, "reviewStatus").text()

    def _click(self, action: str) -> str:
        button = self._button(action)
        assert button is not None, f"The window has no {action} action."
        assert button.isEnabled(), (button.text(), self._status())
        QTest.mouseClick(button, Qt.MouseButton.LeftButton)
        assert self._wait_until(self._button("openReplay").isEnabled), self._status()
        return self._status()

    def _choose_file(self, action: str, path: Path) -> str:
        def selected_file(*args: object) -> tuple[str, str]:
            return str(path), ""

        with self._monkeypatch.context() as chooser:
            chooser.setattr(QFileDialog, "getOpenFileName", selected_file)
            return self._click(action)

    def assess_startup_replay(self, replay: Path) -> None:
        self.close()
        self._review_window(replay_path=replay)
        status = self._click("assessReplay")
        assert status.startswith("Replay assessed."), status

    def open_replay(self, replay: Path) -> None:
        status = self._choose_file("openReplay", replay)
        assert status.startswith("Replay assessed."), status

    def listen_to_take(self, manifest: Path) -> str:
        status = self._choose_file("listenToTake", manifest)
        assert status.startswith("Live review saved."), status
        return self._review_window().findChild(QLineEdit, "savedReviewId").text()

    def import_take(self, manifest: Path) -> None:
        status = self._choose_file("importTake", manifest)
        assert status.startswith("Take imported."), status

    def open_imported_take(self, take_id: str) -> None:
        field = self._review_window().findChild(QLineEdit, "importedTakeId")
        field.clear()
        QTest.keyClicks(field, take_id)
        status = self._click("openImportedTake")
        assert status.startswith("Imported take opened."), status

    def review_selected_take(self) -> str:
        status = self._click("reviewSelectedTake")
        assert status.startswith("Live review saved."), status
        return self._review_window().findChild(QLineEdit, "savedReviewId").text()

    def save_review(self) -> None:
        status = self._click("saveReview")
        assert status.startswith("Review saved."), status

    def expect_save_conflict(self, message: str) -> None:
        status = self._click("saveReview")
        assert message in status, status

    def open_saved_review(self, review_id: str) -> None:
        field = self._review_window().findChild(QLineEdit, "savedReviewId")
        field.clear()
        QTest.keyClicks(field, review_id)
        status = self._click("openSavedReview")
        assert status.startswith("Saved review opened."), status

    def locate_wav(self, wav: Path) -> None:
        self._choose_file("locateWav", wav)

    def review_evidence(self) -> str:
        evidence = self._review_window().findChild(QPlainTextEdit, "reviewEvidence")
        return evidence.toPlainText()

    def expect_revisions(
        self,
        *,
        take_id: str,
        audio_revision: str,
        arrangement_id: str,
        arrangement_revision: str,
    ) -> None:
        evidence = self.review_evidence().splitlines()
        assert f"Take: {take_id}" in evidence, evidence
        assert f"Audio revision: {audio_revision}" in evidence, evidence
        arrangement = f"Arrangement: {arrangement_id} (revision {arrangement_revision})"
        assert arrangement in evidence, evidence

    def expect_observed_words(self, words: str) -> None:
        evidence = self.review_evidence().splitlines()
        assert f"Observed words: {words}" in evidence, evidence

    def expect_single_omission(
        self, word: str, *, inferred_window_ms: tuple[int, int]
    ) -> None:
        evidence = self.review_evidence().splitlines()
        assert "Outcome: Omitted word" in evidence, evidence
        findings = [
            line
            for line in evidence
            if line.startswith(("Missing word:", "Audition window:"))
        ]
        start_ms, end_ms = inferred_window_ms
        assert findings == [
            f"Missing word: {word}",
            f"Audition window: {start_ms}–{end_ms} ms (inferred)",
        ], findings

    def expect_review_matches_arrangement(self) -> None:
        evidence = self.review_evidence().splitlines()
        assert "Outcome: Matches arrangement" in evidence, evidence
        assert not any(line.startswith("Missing word:") for line in evidence), evidence

    def expect_wav_unavailable(self) -> None:
        assert "WAV unavailable" in self._status(), self._status()

    def expect_whole_take_playback_available(self) -> None:
        assert self._button("playTake").isEnabled(), self._status()

    def expect_audition_window(self, *, available: bool) -> None:
        assert self._button("playFinding").isEnabled() == available, self._status()

    def play_audition_window(self) -> None:
        status = self._click("playFinding")
        assert status == "Playing audition window.", status
