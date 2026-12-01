"""Assess, audition, save and reopen an offline take review."""

from collections.abc import Callable
from functools import partial
from pathlib import Path
from typing import Optional

from PySide6.QtCore import Qt
from PySide6.QtGui import QCloseEvent
from PySide6.QtWidgets import (
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPlainTextEdit,
    QPushButton,
    QVBoxLayout,
    QWidget,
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
    ReviewOutcomeView,
    TakeReviewView,
)

from .playback import AudioPlayback

_OUTCOME_TEXT = {
    ReviewOutcomeView.MATCH: "Matches arrangement",
    ReviewOutcomeView.OMISSION: "Omitted word",
    ReviewOutcomeView.INCONCLUSIVE: "Inconclusive",
}
_WAV_UNAVAILABLE = "WAV unavailable for this audio revision."


class TakeReviewWindow(QWidget):
    def __init__(
        self,
        assess: AssessTakePort,
        save: SaveTakeReviewPort,
        get_saved: GetSavedTakeReviewPort,
        replay: Optional[AssessTakeQuery],
        audio_file: Callable[[str, str], Optional[Path]],
        playback: AudioPlayback,
    ) -> None:
        super().__init__()
        self._assess = assess
        self._save = save
        self._get_saved = get_saved
        self._audio_file = audio_file
        self._playback = playback
        self._review: Optional[TakeReviewView] = None
        self._command: Optional[SaveTakeReviewCommand] = None
        self._window: Optional[AuditionWindowView] = None

        self.setWindowTitle("Bible Music · Take Review")
        layout = QVBoxLayout(self)
        actions = QHBoxLayout()
        layout.addLayout(actions)
        assess_button = _button("Assess replay", "assessReplay")
        assess_button.setEnabled(replay is not None)
        if replay is not None:
            assess_button.clicked.connect(partial(self._assess_replay, replay))
        actions.addWidget(assess_button)
        self._save_button = _button("Save review", "saveReview")
        self._save_button.setEnabled(False)
        self._save_button.clicked.connect(self._save_review)
        actions.addWidget(self._save_button)

        saved = QHBoxLayout()
        layout.addLayout(saved)
        self._saved_id = QLineEdit()
        self._saved_id.setObjectName("savedReviewId")
        self._saved_id.setPlaceholderText("Saved review ID")
        self._saved_id.setAccessibleName("Saved review ID")
        self._saved_id.returnPressed.connect(self._open_saved)
        saved.addWidget(self._saved_id)
        open_saved = _button("Open saved review", "openSavedReview")
        open_saved.clicked.connect(self._open_saved)
        saved.addWidget(open_saved)

        self._evidence = QPlainTextEdit()
        self._evidence.setObjectName("reviewEvidence")
        self._evidence.setReadOnly(True)
        self._evidence.setPlaceholderText("Assess a replay or open a saved review.")
        layout.addWidget(self._evidence)
        player = QHBoxLayout()
        layout.addLayout(player)
        self._play_take = _button("Play take", "playTake")
        self._play_take.clicked.connect(partial(self._play, finding=False))
        self._play_finding = _button("Play audition window", "playFinding")
        self._play_finding.clicked.connect(partial(self._play, finding=True))
        self._stop = _button("Stop", "stopPlayback")
        self._stop.clicked.connect(playback.stop)
        for button in (self._play_take, self._play_finding, self._stop):
            player.addWidget(button)
        self._enable_audio(False)
        self._status = QLabel()
        self._status.setObjectName("reviewStatus")
        self._status.setTextFormat(Qt.TextFormat.PlainText)
        self._status.setWordWrap(True)
        layout.addWidget(self._status)
        playback.on_error(self._status.setText)

    def _assess_replay(self, query: AssessTakeQuery) -> None:
        command = SaveTakeReviewCommand(
            query.review_id, query.audio_revision, query.observation
        )
        self._display_result(partial(self._assess, query), "Replay assessed.", command)

    def _save_review(self) -> None:
        if self._command is not None:
            self._display_result(partial(self._save, self._command), "Review saved.")

    def _open_saved(self) -> None:
        review_id = self._saved_id.text().strip()
        if not review_id:
            self._status.setText("Enter a saved review ID.")
            return
        query = GetSavedTakeReviewQuery(review_id)
        self._display_result(partial(self._get_saved, query), "Saved review opened.")

    def _display_result(
        self,
        operation: Callable[[], TakeReviewView],
        status: str,
        command: Optional[SaveTakeReviewCommand] = None,
    ) -> None:
        try:
            review = operation()
        except (LookupError, ValueError, TakeReviewStorageError) as error:
            self._status.setText(str(error))
            return

        self._playback.stop()
        self._review = review
        self._command = command
        self._save_button.setEnabled(command is not None)
        self._saved_id.setText(review.review_id)
        self._evidence.setPlainText(_evidence_text(review))
        finding = next(iter(review.findings), None)
        self._window = None if finding is None else finding.audition_window
        available = self._audio_file(review.take_id, review.audio_revision) is not None
        self._enable_audio(available)
        self._status.setText(status if available else f"{status} {_WAV_UNAVAILABLE}")

    def _enable_audio(self, available: bool) -> None:
        self._play_take.setEnabled(available)
        self._play_finding.setEnabled(available and self._window is not None)
        self._stop.setEnabled(available)

    def _play(self, finding: bool) -> None:
        review = self._review
        if review is None:
            return
        path = self._audio_file(review.take_id, review.audio_revision)
        if path is None:
            self._playback.stop()
            self._enable_audio(False)
            self._status.setText(_WAV_UNAVAILABLE)
            return
        self._playback.play(path, self._window if finding else None)

    def closeEvent(self, event: QCloseEvent) -> None:
        self._playback.stop()
        super().closeEvent(event)


def _button(text: str, name: str) -> QPushButton:
    button = QPushButton(text)
    button.setObjectName(name)
    return button


def _evidence_text(review: TakeReviewView) -> str:
    lines = [f"Outcome: {_OUTCOME_TEXT[review.outcome]}"]
    for finding in review.findings:
        lines.append(f"Missing word: {finding.omitted_word}")
        window = finding.audition_window
        if window is None:
            lines.append("Audition window: timing unavailable")
        else:
            lines.append(
                f"Audition window: {window.start_ms}–{window.end_ms} ms "
                f"({window.precision})"
            )
    lines.extend(
        (
            "",
            f"Review: {review.review_id}",
            f"Take: {review.take_id}",
            f"Audio revision: {review.audio_revision}",
            f"Arrangement: {review.arrangement_id} (revision {review.arrangement_revision})",
            f"Listener: {review.listener} · {review.evidence_source.replace('_', ' ')}",
            "",
            f"Observed words: {' '.join(word.text for word in review.observed_words)}",
        )
    )
    return "\n".join(lines)
