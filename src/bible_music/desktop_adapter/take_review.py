"""Assess, audition, save and reopen an offline take review."""

import logging
from collections.abc import Callable
from copy import replace
from functools import partial
from pathlib import Path
from typing import NamedTuple, Optional, Protocol

from PySide6.QtCore import QObject, Qt, QThread, Slot
from PySide6.QtGui import QCloseEvent
from PySide6.QtWidgets import (
    QFileDialog,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPlainTextEdit,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from bible_music.app.take_review.commands import (
    ImportTakeCommand,
    ListenToTakeCommand,
    SaveTakeReviewCommand,
)
from bible_music.app.take_review.errors import TakeReviewStorageError
from bible_music.app.take_review.ports.inbound import (
    AssessTakePort,
    GetImportedTakePort,
    GetSavedTakeReviewPort,
    ImportTakePort,
    ListenToTakePort,
    SaveTakeReviewPort,
)
from bible_music.app.take_review.queries import (
    AssessTakeQuery,
    GetImportedTakeQuery,
    GetSavedTakeReviewQuery,
)
from bible_music.app.take_review.views import (
    AuditionWindowView,
    ImportedTakeView,
    ReviewOutcomeView,
    TakeReviewView,
)
from bible_music.domain.arrangement import ArrangementRevision
from bible_music.domain.take import AudioRevisionRef

from .playback import AudioPlayback

_LOG = logging.getLogger(__name__)
_OUTCOME_TEXT = {
    ReviewOutcomeView.MATCH: "Matches arrangement",
    ReviewOutcomeView.OMISSION: "Omitted word",
    ReviewOutcomeView.INCONCLUSIVE: "Inconclusive",
}
_WAV_UNAVAILABLE = "WAV unavailable for this audio revision."


class PreparedReplay(NamedTuple):
    query: AssessTakeQuery
    assess: AssessTakePort
    save: SaveTakeReviewPort


class AuditionFiles(Protocol):
    def find(self, revision: AudioRevisionRef) -> Optional[Path]: ...

    def attach(self, revision: AudioRevisionRef, path: Path) -> None: ...


class _ReviewDisplay(NamedTuple):
    view: TakeReviewView
    audio_available: bool
    save: Optional[Callable[[], TakeReviewView]]


class _BackgroundTask(QThread):
    def __init__(self, work: Callable[[], Callable[[], None]], parent: QObject) -> None:
        super().__init__(parent)
        self._work = work
        self.deliver: Callable[[], None]
        self.error: Optional[Exception] = None

    def run(self) -> None:
        try:
            self.deliver = self._work()
        except Exception as error:
            self.error = error


class TakeReviewWindow(QWidget):
    def __init__(
        self,
        load_replay: Callable[[Path], PreparedReplay],
        get_saved: GetSavedTakeReviewPort,
        audio_files: AuditionFiles,
        playback: AudioPlayback,
        replay: Optional[PreparedReplay] = None,
        listen_to_take: Optional[Callable[[Path], TakeReviewView]] = None,
        import_take: Optional[ImportTakePort] = None,
        get_imported_take: Optional[GetImportedTakePort] = None,
        review_imported_take: Optional[ListenToTakePort] = None,
    ) -> None:
        super().__init__()
        self._load_replay = load_replay
        self._listen_to_take = listen_to_take
        self._import_take = import_take
        self._get_imported_take = get_imported_take
        self._review_imported_take = review_imported_take
        self._get_saved = get_saved
        self._audio_files = audio_files
        self._playback = playback
        self._replay = replay
        self._selected_take: Optional[ImportedTakeView] = None
        self._display: Optional[_ReviewDisplay] = None
        self._task: Optional[_BackgroundTask] = None
        self._close_after_task = False

        self.setWindowTitle("Bible Music · Take Review")
        layout = QVBoxLayout(self)
        takes = QHBoxLayout()
        layout.addLayout(takes)
        self._import_button = _button("Import take…", "importTake")
        self._import_button.clicked.connect(self._choose_take_manifest)
        takes.addWidget(self._import_button)
        self._imported_id = QLineEdit()
        self._imported_id.setObjectName("importedTakeId")
        self._imported_id.setPlaceholderText("Imported take ID")
        self._imported_id.setAccessibleName("Imported take ID")
        self._imported_id.returnPressed.connect(self._open_imported_take)
        takes.addWidget(self._imported_id)
        self._open_imported_button = _button("Open imported take", "openImportedTake")
        self._open_imported_button.clicked.connect(self._open_imported_take)
        takes.addWidget(self._open_imported_button)
        self._review_selected_button = _button(
            "Review selected take", "reviewSelectedTake"
        )
        self._review_selected_button.clicked.connect(self._review_selected_take)
        takes.addWidget(self._review_selected_button)

        actions = QHBoxLayout()
        layout.addLayout(actions)
        self._open_replay_button = _button("Open replay…", "openReplay")
        self._open_replay_button.clicked.connect(self._open_replay)
        actions.addWidget(self._open_replay_button)
        self._listen_button = _button("Listen to take…", "listenToTake")
        self._listen_button.clicked.connect(self._listen_live)
        actions.addWidget(self._listen_button)
        self._assess_button = _button("Assess replay", "assessReplay")
        self._assess_button.clicked.connect(self._assess_replay)
        actions.addWidget(self._assess_button)
        self._save_button = _button("Save review", "saveReview")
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
        self._open_saved_button = _button("Open saved review", "openSavedReview")
        self._open_saved_button.clicked.connect(self._open_saved)
        saved.addWidget(self._open_saved_button)

        self._evidence = QPlainTextEdit()
        self._evidence.setObjectName("reviewEvidence")
        self._evidence.setReadOnly(True)
        self._evidence.setPlaceholderText("Open a take or review to get started.")
        layout.addWidget(self._evidence)
        player = QHBoxLayout()
        layout.addLayout(player)
        self._locate_wav = _button("Locate WAV…", "locateWav")
        self._locate_wav.clicked.connect(self._choose_wav)
        player.addWidget(self._locate_wav)
        self._play_take = _button("Play take", "playTake")
        self._play_take.clicked.connect(partial(self._play, finding=False))
        self._play_finding = _button("Play audition window", "playFinding")
        self._play_finding.clicked.connect(partial(self._play, finding=True))
        self._stop = _button("Stop", "stopPlayback")
        self._stop.clicked.connect(playback.stop)
        for button in (self._play_take, self._play_finding, self._stop):
            player.addWidget(button)
        self._status = QLabel()
        self._status.setObjectName("reviewStatus")
        self._status.setTextFormat(Qt.TextFormat.PlainText)
        self._status.setWordWrap(True)
        layout.addWidget(self._status)
        playback.on_error(self._status.setText)
        self._imported_id.textChanged.connect(self._update_controls)
        self._update_controls()

    def _open_replay(self) -> None:
        filename, _ = QFileDialog.getOpenFileName(
            self, "Open replay", "", "Replay manifests (*.json)"
        )
        if filename:
            self._perform(
                "Opening replay…",
                partial(self._load_and_assess, Path(filename)),
                self._show_new_replay,
            )

    def _load_and_assess(self, path: Path) -> tuple[PreparedReplay, _ReviewDisplay]:
        replay = self._load_replay(path)
        return replay, self._assessment(replay)

    def _listen_live(self) -> None:
        listen = self._listen_to_take
        if listen is None:
            return
        filename, _ = QFileDialog.getOpenFileName(
            self, "Listen to a prepared take", "", "Take manifests (*.json)"
        )
        if filename:
            self._perform(
                "Listening to take…",
                lambda: self._review_display(listen(Path(filename))),
                partial(self._show_review, status="Live review saved."),
            )

    def _choose_take_manifest(self) -> None:
        import_take = self._import_take
        if import_take is None:
            return
        filename, _ = QFileDialog.getOpenFileName(
            self, "Import take and arrangement", "", "Take manifests (*.json)"
        )
        if filename:
            self._perform(
                "Importing take…",
                partial(import_take, ImportTakeCommand(filename)),
                partial(self._show_selected_take, status="Take imported."),
            )

    def _open_imported_take(self) -> None:
        get_imported_take = self._get_imported_take
        if get_imported_take is None:
            return
        take_id = self._imported_id.text()
        if not take_id.strip():
            self._status.setText("Enter an imported take ID.")
            return
        self._perform(
            "Opening imported take…",
            partial(get_imported_take, GetImportedTakeQuery(take_id)),
            partial(self._show_selected_take, status="Imported take opened."),
        )

    def _show_selected_take(self, take: ImportedTakeView, status: str) -> None:
        self._selected_take = take
        self._display = None
        self._imported_id.setText(take.take_id)
        self._evidence.setPlainText(
            f"Take: {take.take_id}\n"
            f"Audio revision: {take.audio_revision}\n"
            f"Arrangement: {take.arrangement_id} (revision {take.arrangement_revision})"
        )
        self._status.setText(status)

    def _review_selected_take(self) -> None:
        listen = self._review_imported_take
        take = self._selected_take
        if listen is None or take is None:
            return
        command = ListenToTakeCommand(_audio_ref(take))
        self._perform(
            "Listening to take…",
            lambda: self._review_display(listen(command)),
            partial(self._show_review, status="Live review saved."),
        )

    def _show_new_replay(self, result: tuple[PreparedReplay, _ReviewDisplay]) -> None:
        self._replay, assessment = result
        self._show_review(assessment, status="Replay assessed.")

    def _assess_replay(self) -> None:
        if self._replay is not None:
            self._perform(
                "Assessing replay…",
                partial(self._assessment, self._replay),
                partial(self._show_review, status="Replay assessed."),
            )

    def _assessment(self, replay: PreparedReplay) -> _ReviewDisplay:
        query = replay.query
        review = replay.assess(query)
        command = SaveTakeReviewCommand(
            review.review_id,
            query.audio_revision,
            query.observation,
            _arrangement_ref(review),
            review.arrangement_digest,
        )
        return self._review_display(review, partial(replay.save, command))

    def _save_review(self) -> None:
        display = self._display
        save = display.save if display is not None else None
        if save is not None:
            self._perform(
                "Saving review…",
                lambda: self._review_display(save()),
                partial(self._show_review, status="Review saved."),
            )

    def _open_saved(self) -> None:
        review_id = self._saved_id.text().strip()
        if not review_id:
            self._status.setText("Enter a saved review ID.")
            return
        query = GetSavedTakeReviewQuery(review_id)
        self._perform(
            "Opening saved review…",
            lambda: self._review_display(self._get_saved(query)),
            partial(self._show_review, status="Saved review opened."),
        )

    def _choose_wav(self) -> None:
        display = self._display
        take = display.view if display is not None else self._selected_take
        if take is None:
            return
        filename, _ = QFileDialog.getOpenFileName(
            self, "Locate the WAV for this audio revision", "", "WAV files (*.wav)"
        )
        if filename:
            self._perform(
                "Checking selected WAV…",
                partial(self._audio_files.attach, _audio_ref(take), Path(filename)),
                self._wav_located,
            )

    def _wav_located(self, result: None) -> None:
        if self._display is not None:
            self._display = replace(self._display, audio_available=True)
        self._status.setText("WAV located.")

    def _perform[Result](
        self,
        progress: str,
        operation: Callable[[], Result],
        completed: Callable[[Result], None],
    ) -> None:
        if self._task is not None:
            return

        def work() -> Callable[[], None]:
            return partial(completed, operation())

        self._playback.stop()
        self._status.setText(progress)
        self._task = _BackgroundTask(work, self)
        self._task.finished.connect(
            self._finish_task, Qt.ConnectionType.QueuedConnection
        )
        self._update_controls()
        self._task.start()

    @Slot()
    def _finish_task(self) -> None:
        task = self._task
        if task is None:
            return
        self._task = None
        task.deleteLater()
        closing = self._close_after_task
        self._close_after_task = False
        if task.error is not None:
            self._show_error(task.error)
        elif closing:
            self.close()
            return
        else:
            task.deliver()
        self._update_controls()

    def _show_error(self, error: Exception) -> None:
        if isinstance(error, (LookupError, ValueError, TakeReviewStorageError)):
            self._status.setText(str(error))
            return
        _LOG.error("The desktop review operation failed.", exc_info=error)
        self._status.setText("The review operation failed. See the log for details.")

    def _review_display(
        self,
        review: TakeReviewView,
        save: Optional[Callable[[], TakeReviewView]] = None,
    ) -> _ReviewDisplay:
        path = self._audio_files.find(_audio_ref(review))
        return _ReviewDisplay(review, path is not None, save)

    def _show_review(self, display: _ReviewDisplay, status: str) -> None:
        review = display.view
        take = self._selected_take
        if take is not None and (
            _audio_ref(take) != _audio_ref(review)
            or _arrangement_ref(take) != _arrangement_ref(review)
        ):
            self._selected_take = None
        self._display = display
        self._saved_id.setText(review.review_id)
        self._evidence.setPlainText(_evidence_text(review))
        self._status.setText(
            status if display.audio_available else f"{status} {_WAV_UNAVAILABLE}"
        )

    def _update_controls(self) -> None:
        idle = self._task is None
        display = self._display
        can_play = idle and display is not None and display.audio_available
        take = self._selected_take
        self._import_button.setEnabled(idle and self._import_take is not None)
        self._open_imported_button.setEnabled(
            idle and self._get_imported_take is not None
        )
        self._imported_id.setEnabled(idle and self._get_imported_take is not None)
        self._review_selected_button.setEnabled(
            idle
            and self._review_imported_take is not None
            and take is not None
            and self._imported_id.text() == take.take_id
        )
        self._open_replay_button.setEnabled(idle)
        self._listen_button.setEnabled(idle and self._listen_to_take is not None)
        self._open_saved_button.setEnabled(idle)
        self._saved_id.setEnabled(idle)
        self._assess_button.setEnabled(idle and self._replay is not None)
        self._locate_wav.setEnabled(idle and (display is not None or take is not None))
        self._save_button.setEnabled(
            idle and display is not None and display.save is not None
        )
        self._play_take.setEnabled(can_play)
        self._play_finding.setEnabled(can_play and self._audition_window() is not None)
        self._stop.setEnabled(can_play)

    def _audition_window(self) -> Optional[AuditionWindowView]:
        display = self._display
        if display is None:
            return None
        finding = next(iter(display.view.findings), None)
        return None if finding is None else finding.audition_window

    def _play(self, finding: bool) -> None:
        display = self._display
        if display is None:
            return
        window = self._audition_window() if finding else None
        self._perform(
            "Checking WAV…",
            partial(self._audio_files.find, _audio_ref(display.view)),
            partial(self._start_playback, display=display, window=window),
        )

    def _start_playback(
        self,
        path: Optional[Path],
        display: _ReviewDisplay,
        window: Optional[AuditionWindowView],
    ) -> None:
        if path is None:
            self._display = replace(display, audio_available=False)
            self._status.setText(_WAV_UNAVAILABLE)
            return
        self._status.setText(
            "Playing take." if window is None else "Playing audition window."
        )
        self._playback.play(path, window)

    def closeEvent(self, event: QCloseEvent) -> None:
        self._playback.stop()
        if self._task is not None:
            self._close_after_task = True
            self._status.setText("Finishing the current operation before closing…")
            event.ignore()
            return
        super().closeEvent(event)


def _button(text: str, name: str) -> QPushButton:
    button = QPushButton(text)
    button.setObjectName(name)
    return button


def _audio_ref(take: "TakeReviewView | ImportedTakeView") -> AudioRevisionRef:
    return AudioRevisionRef(take.take_id, take.audio_revision)


def _arrangement_ref(take: "TakeReviewView | ImportedTakeView") -> ArrangementRevision:
    return ArrangementRevision(take.arrangement_id, take.arrangement_revision)


def _evidence_text(review: TakeReviewView) -> str:
    lines = [f"Outcome: {_OUTCOME_TEXT[review.outcome]}"]
    for finding in review.findings:
        lines.append(f"Missing word: {finding.omitted_word}")
        lines.append(f"Arrangement placement: {finding.placement_index + 1}")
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
