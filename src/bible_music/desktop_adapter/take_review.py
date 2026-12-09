"""Browse, review and audition takes in the local workspace."""

import logging
from collections.abc import Callable
from functools import partial
from operator import attrgetter
from typing import NamedTuple, Optional

from PySide6.QtCore import QObject, Qt, QThread, Slot
from PySide6.QtGui import QCloseEvent
from PySide6.QtWidgets import (
    QFileDialog,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QPlainTextEdit,
    QPushButton,
    QTreeWidget,
    QTreeWidgetItem,
    QVBoxLayout,
    QWidget,
)

from bible_music.app.take_review.commands import ExportWavCommand, ListenToTakeCommand
from bible_music.app.take_review.errors import (
    TakeAudioUnavailable,
    TakeReviewStorageError,
)
from bible_music.app.take_review.ports.inbound import (
    BrowseTakesPort,
    ExportWavPort,
    GetAuditionAudioPort,
    GetSavedTakeReviewPort,
    GetTakePort,
    ListenToTakePort,
    ListSavedTakeReviewsPort,
)
from bible_music.app.take_review.queries import (
    BrowseTakesQuery,
    GetAuditionAudioQuery,
    GetSavedTakeReviewQuery,
    GetTakeQuery,
    ListSavedTakeReviewsQuery,
)
from bible_music.app.take_review.views import (
    ArrangementView,
    AuditionAudioView,
    AuditionWindowView,
    BrowseTakesView,
    ExportWavView,
    ReviewOutcomeView,
    SavedTakeReviewSummaryView,
    TakeReviewView,
    TakeView,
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


class _AudioLoad(NamedTuple):
    view: Optional[AuditionAudioView]
    error: str = ""


class _ReviewDisplay(NamedTuple):
    view: TakeReviewView
    audio: _AudioLoad


class _TakeDisplay(NamedTuple):
    take: TakeView
    history: tuple[SavedTakeReviewSummaryView, ...]
    audio: _AudioLoad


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
        get_take: GetTakePort,
        get_saved: GetSavedTakeReviewPort,
        get_audition_audio: GetAuditionAudioPort,
        playback: AudioPlayback,
        export_wav: ExportWavPort,
        listen_to_take: Optional[ListenToTakePort] = None,
        *,
        browse_takes: BrowseTakesPort,
        list_saved_reviews: ListSavedTakeReviewsPort,
    ) -> None:
        super().__init__()
        self._get_take = get_take
        self._listen_to_take = listen_to_take
        self._get_saved = get_saved
        self._export_wav = export_wav
        self._browse_takes = browse_takes
        self._list_saved_reviews = list_saved_reviews
        self._get_audition_audio = get_audition_audio
        self._playback = playback
        self._selected_take: Optional[TakeView] = None
        self._review_summaries: tuple[SavedTakeReviewSummaryView, ...] = ()
        self._review: Optional[TakeReviewView] = None
        self._audition_audio: Optional[AuditionAudioView] = None
        self._task: Optional[_BackgroundTask] = None
        self._close_after_task = False

        self.setWindowTitle("Bible Music · Take Review")
        layout = QVBoxLayout(self)
        takes = QHBoxLayout()
        layout.addLayout(takes)
        self._take_id = QLineEdit()
        self._take_id.setObjectName("takeId")
        self._take_id.setPlaceholderText("Take ID")
        self._take_id.setAccessibleName("Take ID")
        self._take_id.returnPressed.connect(self._open_take)
        takes.addWidget(self._take_id)
        self._open_take_button = _button("Open take", "openTake")
        self._open_take_button.clicked.connect(self._open_take)
        takes.addWidget(self._open_take_button)
        self._review_selected_button = _button(
            "Review selected take", "reviewSelectedTake"
        )
        self._review_selected_button.clicked.connect(self._review_selected_take)
        takes.addWidget(self._review_selected_button)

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

        self._add_browser(layout)

        self._evidence = QPlainTextEdit()
        self._evidence.setObjectName("reviewEvidence")
        self._evidence.setReadOnly(True)
        self._evidence.setPlaceholderText("Open a take or review to get started.")
        layout.addWidget(self._evidence)
        player = QHBoxLayout()
        layout.addLayout(player)
        self._play_take = _button("Play take", "playTake")
        self._play_take.clicked.connect(partial(self._play, finding=False))
        self._play_finding = _button("Play audition window", "playFinding")
        self._play_finding.clicked.connect(partial(self._play, finding=True))
        self._stop = _button("Stop", "stopPlayback")
        self._stop.clicked.connect(playback.stop)
        self._export_button = _button("Export WAV…", "exportWav")
        self._export_button.clicked.connect(self._choose_export)
        for button in (
            self._play_take,
            self._play_finding,
            self._stop,
            self._export_button,
        ):
            player.addWidget(button)
        self._status = QLabel()
        self._status.setObjectName("reviewStatus")
        self._status.setTextFormat(Qt.TextFormat.PlainText)
        self._status.setWordWrap(True)
        layout.addWidget(self._status)
        playback.on_error(self._status.setText)
        self._take_id.textChanged.connect(self._update_controls)
        self._update_controls()
        self.resize(self.sizeHint().boundedTo(self.screen().availableGeometry().size()))

    def _add_browser(self, layout: QVBoxLayout) -> None:
        browser = QHBoxLayout()
        layout.addLayout(browser)
        catalog = QVBoxLayout()
        browser.addLayout(catalog)
        catalog_actions = QHBoxLayout()
        catalog.addLayout(catalog_actions)
        self._browse_button = _button("Browse takes", "browseTakes")
        self._browse_button.clicked.connect(self._browse)
        catalog_actions.addWidget(self._browse_button)
        self._open_browsed_button = _button("Open selected take", "openBrowsedTake")
        self._open_browsed_button.clicked.connect(self._open_browsed_take)
        catalog_actions.addWidget(self._open_browsed_button)
        self._take_browser = QTreeWidget()
        self._take_browser.setObjectName("takeBrowser")
        self._take_browser.setAccessibleName("Song passages and takes")
        self._take_browser.setHeaderLabel("Song passages and takes")
        header = self._take_browser.header()
        header.setStretchLastSection(False)
        header.setSectionResizeMode(QHeaderView.ResizeMode.ResizeToContents)
        self._take_browser.itemSelectionChanged.connect(self._update_controls)
        catalog.addWidget(self._take_browser)

        arrangement = QVBoxLayout()
        browser.addLayout(arrangement)
        arrangement.addWidget(QLabel("Arrangement"))
        self._arrangement = QPlainTextEdit()
        self._arrangement.setObjectName("takeArrangement")
        self._arrangement.setAccessibleName("Arrangement")
        self._arrangement.setReadOnly(True)
        self._arrangement.setPlaceholderText("Open a take to see its arrangement.")
        arrangement.addWidget(self._arrangement)

        history = QVBoxLayout()
        browser.addLayout(history)
        self._open_history_button = _button("Open selected review", "openHistoryReview")
        self._open_history_button.clicked.connect(self._open_history_review)
        history.addWidget(self._open_history_button)
        self._history_hint = QLabel("Open a take to see its saved reviews.")
        self._history_hint.setObjectName("reviewHistoryHint")
        self._history_hint.setWordWrap(True)
        history.addWidget(self._history_hint)
        self._review_history = QListWidget()
        self._review_history.setObjectName("reviewHistory")
        self._review_history.setAccessibleName("Saved reviews")
        self._review_history.itemSelectionChanged.connect(self._update_controls)
        history.addWidget(self._review_history)

    def _browse(self) -> None:
        self._perform(
            "Loading registered takes…",
            partial(self._browse_takes, BrowseTakesQuery()),
            self._show_catalog,
        )

    def _show_catalog(self, catalog: BrowseTakesView) -> None:
        self._take_browser.clear()
        for passage in catalog.passages:
            label = (
                f"{passage.edition} · words {passage.source_start + 1}–"
                f"{passage.source_stop} · {passage.plan_id} "
                f"(revision {passage.plan_revision})"
            )
            group = QTreeWidgetItem(self._take_browser, [label])
            group.setToolTip(0, label)
            for take_id in passage.take_ids:
                item = QTreeWidgetItem(group, [take_id])
                item.setData(0, Qt.ItemDataRole.UserRole, take_id)
                item.setToolTip(0, take_id)
        self._take_browser.expandAll()
        self._status.setText(
            "Takes listed." if catalog.passages else "No registered takes."
        )

    def _browsed_take_id(self) -> Optional[str]:
        item = next(iter(self._take_browser.selectedItems()), None)
        return None if item is None else item.data(0, Qt.ItemDataRole.UserRole)

    def _open_browsed_take(self) -> None:
        take_id = self._browsed_take_id()
        if take_id is not None:
            self._open_take_by_id(take_id)

    def _open_take(self) -> None:
        take_id = self._take_id.text()
        if not take_id.strip():
            self._status.setText("Enter a take ID.")
            return
        self._open_take_by_id(take_id)

    def _open_take_by_id(self, take_id: str) -> None:
        self._perform(
            "Opening take…",
            partial(self._load_take_display, take_id),
            self._show_selected_take,
        )

    def _load_take_display(self, take_id: str) -> _TakeDisplay:
        take = self._get_take(GetTakeQuery(take_id))
        revision = _audio_ref(take)
        history = self._list_saved_reviews(ListSavedTakeReviewsQuery(revision))
        return _TakeDisplay(take, history.reviews, self._load_audio(revision))

    def _show_selected_take(self, display: _TakeDisplay) -> None:
        take = display.take
        self._selected_take = take
        self._review = None
        self._take_id.setText(take.take_id)
        self._arrangement.setPlainText(_arrangement_text(take.arrangement))
        self._show_history(display.history)
        self._evidence.setPlainText(
            f"Take: {take.take_id}\n"
            f"Audio revision: {take.audio_revision}\n"
            f"Arrangement: {take.arrangement_id} (revision {take.arrangement_revision})"
        )
        self._show_audio_status(display.audio, "Take opened.")

    def _show_history(self, summaries: tuple[SavedTakeReviewSummaryView, ...]) -> None:
        self._review_summaries = summaries
        self._review_history.clear()
        for summary in summaries:
            source = summary.evidence_source.replace("_", " ")
            text = (
                f"{_OUTCOME_TEXT[summary.outcome]} · {summary.listener} · "
                f"{source} · {summary.review_id}"
            )
            item = QListWidgetItem(text)
            item.setToolTip(text)
            item.setData(Qt.ItemDataRole.UserRole, summary.review_id)
            self._review_history.addItem(item)
        self._history_hint.setText(
            "Open a take to see its saved reviews."
            if self._selected_take is None
            else "No saved reviews for this audio revision."
        )
        self._history_hint.setVisible(not summaries)

    def _review_selected_take(self) -> None:
        listen = self._listen_to_take
        take = self._selected_take
        if listen is None or take is None:
            return
        command = ListenToTakeCommand(_audio_ref(take))
        self._perform(
            "Listening to take…",
            lambda: self._review_display(listen(command)),
            self._show_saved_result,
        )

    def _show_saved_result(self, display: _ReviewDisplay) -> None:
        self._show_review(display, status="Review saved.")
        if self._selected_take is None:
            return
        review = display.view
        summaries = {summary.review_id: summary for summary in self._review_summaries}
        summaries[review.review_id] = SavedTakeReviewSummaryView(
            review.review_id, review.listener, review.evidence_source, review.outcome
        )
        self._show_history(
            tuple(sorted(summaries.values(), key=attrgetter("review_id")))
        )

    def _history_review_id(self) -> Optional[str]:
        item = next(iter(self._review_history.selectedItems()), None)
        return None if item is None else item.data(Qt.ItemDataRole.UserRole)

    def _open_history_review(self) -> None:
        review_id = self._history_review_id()
        if review_id is not None:
            self._open_review_by_id(review_id)

    def _open_saved(self) -> None:
        review_id = self._saved_id.text().strip()
        if not review_id:
            self._status.setText("Enter a saved review ID.")
            return
        self._open_review_by_id(review_id)

    def _open_review_by_id(self, review_id: str) -> None:
        query = GetSavedTakeReviewQuery(review_id)
        self._perform(
            "Opening saved review…",
            lambda: self._review_display(self._get_saved(query)),
            partial(self._show_review, status="Saved review opened."),
        )

    def _choose_export(self) -> None:
        review = self._review
        if review is None:
            return
        filename, _ = QFileDialog.getSaveFileName(
            self, "Export the reviewed WAV", "take.wav", "WAV files (*.wav)"
        )
        if filename:
            command = ExportWavCommand(_audio_ref(review), filename)
            self._perform(
                "Exporting WAV…",
                partial(self._export_wav, command),
                self._wav_exported,
            )

    def _wav_exported(self, result: ExportWavView) -> None:
        self._status.setText(f"WAV exported. {result.destination}")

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

    def _load_audio(self, revision: AudioRevisionRef) -> _AudioLoad:
        cached = self._audition_audio
        if cached is not None and _audio_ref(cached) == revision:
            return _AudioLoad(cached)
        try:
            return _AudioLoad(self._get_audition_audio(GetAuditionAudioQuery(revision)))
        except (TakeAudioUnavailable, TakeReviewStorageError) as error:
            return _AudioLoad(None, str(error))
        except Exception:
            _LOG.exception("The audition audio could not be loaded.")
            return _AudioLoad(None, "The audition audio could not be loaded.")

    def _review_display(self, review: TakeReviewView) -> _ReviewDisplay:
        return _ReviewDisplay(review, self._load_audio(_audio_ref(review)))

    def _show_review(self, display: _ReviewDisplay, status: str) -> None:
        review = display.view
        take = self._selected_take
        if take is not None and (
            _audio_ref(take) != _audio_ref(review)
            or _arrangement_ref(take) != _arrangement_ref(review)
        ):
            self._selected_take = None
            self._arrangement.clear()
            self._show_history(())
        self._review = review
        self._saved_id.setText(review.review_id)
        self._evidence.setPlainText(_evidence_text(review))
        self._show_audio_status(display.audio, status)

    def _show_audio_status(self, audio: _AudioLoad, status: str) -> None:
        self._audition_audio = audio.view
        self._status.setText(f"{status} {audio.error}" if audio.error else status)

    def _update_controls(self) -> None:
        idle = self._task is None
        can_play = idle and self._audition_audio is not None
        take = self._selected_take
        self._open_take_button.setEnabled(idle)
        self._take_id.setEnabled(idle)
        self._review_selected_button.setEnabled(
            idle
            and self._listen_to_take is not None
            and take is not None
            and self._take_id.text() == take.take_id
        )
        self._open_saved_button.setEnabled(idle)
        self._saved_id.setEnabled(idle)
        self._update_browser_controls(idle)
        self._play_take.setEnabled(can_play)
        self._play_finding.setEnabled(can_play and self._audition_window() is not None)
        self._stop.setEnabled(can_play)
        self._export_button.setEnabled(can_play and self._review is not None)

    def _update_browser_controls(self, idle: bool) -> None:
        self._browse_button.setEnabled(idle)
        self._take_browser.setEnabled(idle)
        self._review_history.setEnabled(idle)
        self._open_browsed_button.setEnabled(
            idle and self._browsed_take_id() is not None
        )
        self._open_history_button.setEnabled(
            idle and self._history_review_id() is not None
        )

    def _audition_window(self) -> Optional[AuditionWindowView]:
        review = self._review
        if review is None:
            return None
        finding = next(iter(review.findings), None)
        return None if finding is None else finding.audition_window

    def _play(self, finding: bool) -> None:
        audio = self._audition_audio
        if audio is None:
            return
        window = self._audition_window() if finding else None
        self._status.setText(
            "Playing take." if window is None else "Playing audition window."
        )
        self._playback.play(audio.wav, window)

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


def _audio_ref(
    take: "TakeReviewView | TakeView | AuditionAudioView",
) -> AudioRevisionRef:
    return AudioRevisionRef(take.take_id, take.audio_revision)


def _arrangement_ref(take: "TakeReviewView | TakeView") -> ArrangementRevision:
    return ArrangementRevision(take.arrangement_id, take.arrangement_revision)


def _arrangement_text(arrangement: ArrangementView) -> str:
    lines: list[str] = []
    for placement in arrangement.placements:
        repeat = " (repeat)" if placement.repeat else ""
        lines.append(
            f"{placement.section} · {placement.voice}{repeat}: "
            f"{' '.join(placement.words)}"
        )
    return "\n".join(lines)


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
