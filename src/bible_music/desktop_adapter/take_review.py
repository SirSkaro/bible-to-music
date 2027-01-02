"""Render the take review view model and forward producer input."""

from functools import partial
from typing import Optional

from PySide6.QtCore import QSignalBlocker, Qt
from PySide6.QtGui import QCloseEvent
from PySide6.QtWidgets import (
    QComboBox,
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
from reactivex.disposable import SingleAssignmentDisposable

from .keeper_controls import KeeperControls
from .production_deletion import choose_retained_takes, confirm_deletion
from .take_review_gateway_contract import AudioRevisionReference, ReviewSummary
from .take_review_presenter import (
    AudioRevisionRow,
    ReviewRow,
    SongPassageRow,
    TakeReviewPresenter,
    TakeReviewVm,
)


class TakeReviewWindow(QWidget):
    def __init__(self, presenter: TakeReviewPresenter) -> None:
        super().__init__()
        self._presenter = presenter
        self._catalog_rows: tuple[SongPassageRow, ...] = ()
        self._history_rows: tuple[ReviewRow, ...] = ()
        self._finding_labels: tuple[str, ...] = ()
        self._revision_rows: tuple[AudioRevisionRow, ...] = ()
        self._repair_join_positions: tuple[int, ...] = ()
        self._selected_audio_revision: Optional[str] = None
        self._catalog_items: dict[str, QTreeWidgetItem] = {}
        self._history_items: dict[str, QListWidgetItem] = {}
        self._keeper_controls: Optional[KeeperControls] = None

        self.setWindowTitle("Bible Music · Take Review")
        layout = QVBoxLayout(self)
        self._layout = layout
        takes = QHBoxLayout()
        layout.addLayout(takes)
        self._take_id = QLineEdit()
        self._take_id.setObjectName("takeId")
        self._take_id.setPlaceholderText("Take ID")
        self._take_id.setAccessibleName("Take ID")
        self._take_id.textChanged.connect(presenter.take_id_edited)
        self._take_id.returnPressed.connect(presenter.open_take)
        takes.addWidget(self._take_id)
        self._open_take_button = _button("Open take", "openTake")
        self._open_take_button.clicked.connect(presenter.open_take)
        takes.addWidget(self._open_take_button)
        self._review_selected_button = _button(
            "Review selected take", "reviewSelectedTake"
        )
        self._review_selected_button.clicked.connect(presenter.review_selected_take)
        takes.addWidget(self._review_selected_button)

        saved = QHBoxLayout()
        layout.addLayout(saved)
        self._saved_id = QLineEdit()
        self._saved_id.setObjectName("savedReviewId")
        self._saved_id.setPlaceholderText("Saved review ID")
        self._saved_id.setAccessibleName("Saved review ID")
        self._saved_id.textChanged.connect(presenter.saved_id_edited)
        self._saved_id.returnPressed.connect(presenter.open_saved_review)
        saved.addWidget(self._saved_id)
        self._open_saved_button = _button("Open saved review", "openSavedReview")
        self._open_saved_button.clicked.connect(presenter.open_saved_review)
        saved.addWidget(self._open_saved_button)

        self._add_browser(layout)
        self._add_repair_controls(layout)

        review = QHBoxLayout()
        layout.addLayout(review)
        self._evidence = QPlainTextEdit()
        self._evidence.setObjectName("reviewEvidence")
        self._evidence.setAccessibleName("Review evidence and screening")
        self._evidence.setReadOnly(True)
        self._evidence.setPlaceholderText("Open a take or review to get started.")
        review.addWidget(self._evidence, stretch=1)
        findings = QVBoxLayout()
        review.addLayout(findings)
        self._findings_label = QLabel("Findings")
        findings.addWidget(self._findings_label)
        self._review_findings = QListWidget()
        self._review_findings.setObjectName("reviewFindings")
        self._review_findings.setAccessibleName("Findings")
        self._review_findings.setWordWrap(True)
        self._review_findings.currentRowChanged.connect(presenter.select_finding)
        findings.addWidget(self._review_findings)
        player = QHBoxLayout()
        layout.addLayout(player)
        self._play_take = _button("Play take", "playTake")
        self._play_take.clicked.connect(presenter.play_take)
        self._play_finding = _button("Play audition window", "playFinding")
        self._play_finding.clicked.connect(presenter.play_finding)
        self._stop = _button("Stop", "stopPlayback")
        self._stop.clicked.connect(presenter.stop_playback)
        self._export_button = _button("Export WAV…", "exportWav")
        self._export_button.clicked.connect(self._export_wav)
        for button in (
            self._play_take,
            self._play_finding,
            self._stop,
            self._export_button,
        ):
            player.addWidget(button)
        self._show_keepers = _button("Keeper selection", "showKeeperSelection")
        self._show_keepers.setCheckable(True)
        self._show_keepers.toggled.connect(self._toggle_keepers)
        player.addWidget(self._show_keepers)
        self._status = QLabel()
        self._status.setObjectName("reviewStatus")
        self._status.setTextFormat(Qt.TextFormat.PlainText)
        self._status.setWordWrap(True)
        layout.addWidget(self._status)
        self._view_subscription = SingleAssignmentDisposable()
        self._view_subscription.disposable = presenter.vm.subscribe(self._render)
        self.resize(self.sizeHint().boundedTo(self.screen().availableGeometry().size()))

    def browse(self) -> None:
        self._presenter.browse()

    def review_saved(self, ref: AudioRevisionReference, summary: ReviewSummary) -> None:
        self._presenter.review_saved(ref, summary)

    def refresh_catalog(self) -> None:
        self._presenter.refresh_catalog()

    def restrict_to_catalog(self) -> None:
        for widget in (
            self._take_id,
            self._open_take_button,
            self._saved_id,
            self._open_saved_button,
        ):
            widget.hide()

    def _add_browser(self, layout: QVBoxLayout) -> None:
        browser = QHBoxLayout()
        layout.addLayout(browser)
        catalog = QVBoxLayout()
        browser.addLayout(catalog)
        catalog_actions = QHBoxLayout()
        catalog.addLayout(catalog_actions)
        self._browse_button = _button("Browse takes", "browseTakes")
        self._browse_button.clicked.connect(self._presenter.browse)
        catalog_actions.addWidget(self._browse_button)
        self._open_browsed_button = _button("Open selected take", "openBrowsedTake")
        self._open_browsed_button.clicked.connect(self._presenter.open_browsed_take)
        catalog_actions.addWidget(self._open_browsed_button)
        self._take_browser = QTreeWidget()
        self._take_browser.setObjectName("takeBrowser")
        self._take_browser.setAccessibleName("Song passages and takes")
        self._take_browser.setHeaderLabel("Song passages and takes")
        header = self._take_browser.header()
        header.setStretchLastSection(False)
        header.setSectionResizeMode(QHeaderView.ResizeMode.ResizeToContents)
        self._take_browser.itemSelectionChanged.connect(self._catalog_selection_changed)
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
        self._open_history_button.clicked.connect(self._presenter.open_history_review)
        history.addWidget(self._open_history_button)
        self._history_hint = QLabel()
        self._history_hint.setObjectName("reviewHistoryHint")
        self._history_hint.setWordWrap(True)
        history.addWidget(self._history_hint)
        self._review_history = QListWidget()
        self._review_history.setObjectName("reviewHistory")
        self._review_history.setAccessibleName("Saved reviews")
        self._review_history.itemSelectionChanged.connect(
            self._history_selection_changed
        )
        history.addWidget(self._review_history)

    def _add_repair_controls(self, layout: QVBoxLayout) -> None:
        controls = QHBoxLayout()
        layout.addLayout(controls)
        self._revisions = QComboBox()
        self._revisions.setObjectName("audioRevisions")
        self._revisions.setAccessibleName("Audio revision")
        self._revisions.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToContents)
        self._revisions.currentIndexChanged.connect(self._audio_revision_changed)
        controls.addWidget(QLabel("Audio revision"))
        controls.addWidget(self._revisions)
        self._join_times = QLineEdit()
        self._join_times.setObjectName("repairJoinTimes")
        self._join_times.setAccessibleName("Join times in milliseconds")
        self._join_times.setPlaceholderText(
            "Optional join times in ms, separated by commas"
        )
        controls.addWidget(self._join_times)
        self._register_repair_button = _button("Import repaired WAV…", "registerRepair")
        self._register_repair_button.clicked.connect(self._register_repair)
        controls.addWidget(self._register_repair_button)
        self._delete_take_button = _button("Delete take…", "deleteTake")
        self._delete_take_button.clicked.connect(self._delete_take)
        controls.addWidget(self._delete_take_button)

        join_controls = QHBoxLayout()
        layout.addLayout(join_controls)
        self._repair_joins = QListWidget()
        self._repair_joins.setObjectName("repairJoins")
        self._repair_joins.setAccessibleName("Repair joins")
        self._repair_joins.setMaximumHeight(64)
        self._repair_joins.currentRowChanged.connect(self._presenter.select_repair_join)
        join_controls.addWidget(self._repair_joins)
        self._play_repair_join = _button("Play repair join", "playRepairJoin")
        self._play_repair_join.clicked.connect(self._presenter.play_repair_join)
        join_controls.addWidget(self._play_repair_join)

    def _render_repair_controls(self, view: TakeReviewVm) -> None:
        if view.selected_audio_revision != self._selected_audio_revision:
            self._selected_audio_revision = view.selected_audio_revision
            self._join_times.clear()
        with QSignalBlocker(self._revisions):
            if view.audio_revisions != self._revision_rows:
                self._revision_rows = view.audio_revisions
                self._revisions.clear()
                for row in self._revision_rows:
                    self._revisions.addItem(row.label, row.revision)
            self._revisions.setCurrentIndex(
                self._revisions.findData(view.selected_audio_revision)
            )
        with QSignalBlocker(self._repair_joins):
            if view.repair_joins != self._repair_join_positions:
                self._repair_join_positions = view.repair_joins
                self._repair_joins.clear()
                self._repair_joins.addItems(
                    [f"{position} ms" for position in view.repair_joins]
                )
            self._repair_joins.setCurrentRow(view.repair_join_index)

        has_joins = bool(view.repair_joins)
        self._repair_joins.setVisible(has_joins)
        self._play_repair_join.setVisible(has_joins)
        self._repair_joins.setEnabled(view.idle)
        self._revisions.setEnabled(
            view.register_repair_enabled and len(view.audio_revisions) > 1
        )
        self._join_times.setEnabled(view.register_repair_enabled)
        self._register_repair_button.setEnabled(view.register_repair_enabled)
        self._delete_take_button.setEnabled(view.delete_take_enabled)
        self._play_repair_join.setEnabled(view.play_repair_join_enabled)

    def _audio_revision_changed(self, index: int) -> None:
        revision = self._revisions.itemData(index)
        if isinstance(revision, str):
            self._presenter.select_audio_revision(revision)

    def _register_repair(self) -> None:
        self._presenter.register_repair(
            self._join_times.text(), self._choose_repair_source
        )

    def _delete_take(self) -> None:
        self._presenter.delete_take(partial(confirm_deletion, self))

    def _clean_up_song_passage(self) -> None:
        self._presenter.clean_up_song_passage(
            partial(choose_retained_takes, self), partial(confirm_deletion, self)
        )

    def _choose_repair_source(self) -> str:
        filename, _ = QFileDialog.getOpenFileName(
            self, "Import repaired WAV", "", "WAV audio (*.wav)"
        )
        return filename

    def _render(self, view: TakeReviewVm) -> None:
        _set_input_text(self._take_id, view.take_id)
        _set_input_text(self._saved_id, view.saved_review_id)
        _set_editor_text(self._arrangement, view.arrangement)
        _set_editor_text(self._evidence, view.evidence)
        self._status.setText(view.status)
        self._history_hint.setText(view.history_hint)
        self._history_hint.setVisible(view.history_hint_visible)
        self._render_catalog(view.catalog, view.browsed_take_id)
        self._render_history(view.history, view.history_review_id)
        self._render_findings(view.findings, view.finding_index)
        self._render_repair_controls(view)

        for widget in (
            self._open_take_button,
            self._take_id,
            self._open_saved_button,
            self._saved_id,
            self._browse_button,
            self._take_browser,
            self._review_history,
            self._review_findings,
        ):
            widget.setEnabled(view.idle)
        self._review_selected_button.setEnabled(view.review_selected_enabled)
        self._open_browsed_button.setEnabled(view.open_browsed_enabled)
        self._open_history_button.setEnabled(view.open_history_enabled)
        self._play_take.setEnabled(view.play_take_enabled)
        self._play_finding.setEnabled(view.play_finding_enabled)
        self._stop.setEnabled(
            view.play_take_enabled
            or view.keepers.can_act_on_finalist
            or view.keepers.can_act_on_keeper
        )
        self._export_button.setEnabled(view.export_enabled)
        self._show_keepers.setVisible(view.keepers.available)
        self._show_keepers.setEnabled(
            view.keepers.can_compare or (view.idle and self._show_keepers.isChecked())
        )
        if self._keeper_controls is not None:
            self._keeper_controls.render(view.keepers)
        if view.closed:
            self.close()

    def _toggle_keepers(self, shown: bool) -> None:
        if self._keeper_controls is None:
            self._keeper_controls = KeeperControls(
                self._presenter.keepers, self._clean_up_song_passage
            )
            self._layout.insertWidget(
                self._layout.indexOf(self._status), self._keeper_controls
            )
        self._keeper_controls.setVisible(shown)
        if shown:
            available = self.screen().availableGeometry().size()
            self.resize(self.size().expandedTo(self.sizeHint()).boundedTo(available))
            self._presenter.keepers.show_keeper_selection()

    def _render_catalog(
        self, rows: tuple[SongPassageRow, ...], selected_id: Optional[str]
    ) -> None:
        with QSignalBlocker(self._take_browser):
            if rows != self._catalog_rows:
                self._catalog_rows = rows
                self._catalog_items.clear()
                self._take_browser.clear()
                for row in rows:
                    group = QTreeWidgetItem(self._take_browser, [row.label])
                    group.setToolTip(0, row.label)
                    for take_id in row.take_ids:
                        item = QTreeWidgetItem(group, [take_id])
                        item.setData(0, Qt.ItemDataRole.UserRole, take_id)
                        item.setToolTip(0, take_id)
                        self._catalog_items[take_id] = item
                self._take_browser.expandAll()

            if selected_id is not None:
                self._take_browser.setCurrentItem(self._catalog_items.get(selected_id))
            elif self._browsed_take_id() is not None:
                self._take_browser.setCurrentItem(None)

    def _render_history(
        self, rows: tuple[ReviewRow, ...], selected_id: Optional[str]
    ) -> None:
        with QSignalBlocker(self._review_history):
            if rows != self._history_rows:
                self._history_rows = rows
                self._history_items.clear()
                self._review_history.clear()
                for row in rows:
                    item = QListWidgetItem(row.label)
                    item.setToolTip(row.label)
                    item.setData(Qt.ItemDataRole.UserRole, row.review_id)
                    self._review_history.addItem(item)
                    self._history_items[row.review_id] = item

            item = (
                self._history_items.get(selected_id)
                if selected_id is not None
                else None
            )
            self._review_history.setCurrentItem(item)

    def _render_findings(
        self, labels: tuple[str, ...], selected_index: Optional[int]
    ) -> None:
        self._findings_label.setVisible(bool(labels))
        self._review_findings.setVisible(bool(labels))
        with QSignalBlocker(self._review_findings):
            if labels != self._finding_labels:
                self._finding_labels = labels
                self._review_findings.clear()
                self._review_findings.addItems(labels)

            selected = (
                None
                if selected_index is None
                else self._review_findings.item(selected_index)
            )
            self._review_findings.setCurrentItem(selected)

    def _browsed_take_id(self) -> Optional[str]:
        item = next(iter(self._take_browser.selectedItems()), None)
        return None if item is None else item.data(0, Qt.ItemDataRole.UserRole)

    def _history_review_id(self) -> Optional[str]:
        item = next(iter(self._review_history.selectedItems()), None)
        return None if item is None else item.data(Qt.ItemDataRole.UserRole)

    def _catalog_selection_changed(self) -> None:
        self._presenter.select_browsed_take(self._browsed_take_id())

    def _history_selection_changed(self) -> None:
        self._presenter.select_history_review(self._history_review_id())

    def _export_wav(self) -> None:
        self._presenter.export_wav(self._choose_export_destination)

    def _choose_export_destination(self) -> str:
        filename, _ = QFileDialog.getSaveFileName(
            self, "Export the reviewed WAV", "take.wav", "WAV files (*.wav)"
        )
        return filename

    def closeEvent(self, event: QCloseEvent) -> None:
        if self._presenter.request_close():
            self._view_subscription.dispose()
            super().closeEvent(event)
        else:
            event.ignore()


def _button(text: str, name: str) -> QPushButton:
    button = QPushButton(text)
    button.setObjectName(name)
    return button


def _set_input_text(widget: QLineEdit, text: str) -> None:
    if widget.text() != text:
        with QSignalBlocker(widget):
            widget.setText(text)


def _set_editor_text(widget: QPlainTextEdit, text: str) -> None:
    # Qt's toPlainText normalizes nonbreaking spaces in the approved prompt.
    if widget.document().toRawText().replace("\u2029", "\n") != text:
        widget.setPlainText(text)
