"""Preview and save pinned and artist-proposed song boundaries."""

from PySide6.QtCore import QMargins, QSignalBlocker, QSize, Qt, Signal
from PySide6.QtGui import QCloseEvent
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QFormLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QPlainTextEdit,
    QPushButton,
    QSplitter,
    QVBoxLayout,
    QWidget,
)

from bible_music.app.passage_planning.views import SavedPassageView

from .passage_presenter import BoundaryRow, Ending, PassagePresenter, PassageVm, Source


class PassagePlanner(QWidget):
    saved = Signal(object)
    cancelled = Signal()

    def __init__(self, presenter: PassagePresenter[SavedPassageView]) -> None:
        super().__init__()
        self._presenter = presenter
        layout = QVBoxLayout(self)
        back = QPushButton("Back to Passages")
        back.clicked.connect(self.cancelled)
        layout.addWidget(back, alignment=Qt.AlignmentFlag.AlignLeft)
        heading = QLabel("<b>New passage</b>")
        layout.addWidget(heading)
        form = QFormLayout()
        self._form = form
        layout.addLayout(form)
        self._translation = QLineEdit()
        self._translation.setObjectName("scriptureTranslation")
        form.addRow("Translation", self._translation)
        self._reference = QLineEdit()
        self._reference.setObjectName("scriptureReference")
        self._reference.setPlaceholderText("Titus 1:1–4")
        form.addRow("Scripture range", self._reference)
        self._text = QPlainTextEdit()
        self._text.setMaximumHeight(self._text.minimumSizeHint().height())
        self._text.setObjectName("sourcePassageText")
        self._text.setPlaceholderText(
            "Paste the numbered text through the end of the final verse."
        )
        form.addRow("Source passage", self._text)
        self._source_endpoint = QComboBox()
        self._source_endpoint.setObjectName("sourceEndpoint")
        form.addRow("Source endpoint", self._source_endpoint)
        self._ending = QComboBox()
        self._ending.setObjectName("permittedEnding")
        self._ending.addItems(list(Ending))
        form.addRow("Permitted endings", self._ending)
        self._verse_end = QCheckBox("Require a verse ending")
        form.addRow(self._verse_end)
        self._add_plan(layout)
        self._add_actions(layout)
        self._reference.textChanged.connect(self._edited)
        self._text.textChanged.connect(self._edited)
        self._translation.textChanged.connect(self._edited)
        self._ending.currentIndexChanged.connect(self._edited)
        self._verse_end.toggled.connect(self._edited)
        self._reference.returnPressed.connect(presenter.preview)
        self._source_endpoint.currentIndexChanged.connect(self._choose_source_endpoint)
        self._view_subscription = presenter.vm.subscribe(self._render)
        self._saved_subscription = presenter.saved.subscribe(self.saved.emit)

    def _add_plan(self, layout: QVBoxLayout) -> None:
        panels = QSplitter()
        layout.addWidget(panels)
        controls = QWidget()
        boundaries = QVBoxLayout(controls)
        boundaries.setContentsMargins(QMargins())
        boundaries.addWidget(
            _Heading(
                "Song boundaries",
                "Check a boundary to pin it. Only pins survive a new proposal.",
            )
        )
        self._cuts = QListWidget()
        self._cuts.setObjectName("songBoundaries")
        self._cuts.setAccessibleName("Song boundaries")
        self._cuts.setWordWrap(True)
        self._cuts.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self._cuts.itemChanged.connect(self._pin_changed)
        self._cuts.currentRowChanged.connect(self._update_removal)
        self._rows: tuple[BoundaryRow, ...] = ()
        boundaries.addWidget(self._cuts)
        self._remove = QPushButton("Remove selected cut")
        self._remove.setObjectName("removeSongBoundary")
        self._remove.clicked.connect(self._remove_selected)
        boundaries.addWidget(self._remove)
        panels.addWidget(controls)
        review = QWidget()
        songs = QVBoxLayout(review)
        songs.setContentsMargins(QMargins())
        songs.addWidget(
            _Heading(
                "Passage plan",
                "Preview your edits and check each song’s words before saving.",
            )
        )
        self._status = QPlainTextEdit()
        self._status.setObjectName("passagePreviewStatus")
        self._status.setAccessibleName("Passage plan preview")
        self._status.setReadOnly(True)
        self._status.setPlaceholderText(
            "Preview the plan to choose cuts yourself, or ask the artist to propose cuts. "
            "Only pinned cuts stay fixed when you ask again."
        )
        songs.addWidget(self._status)
        panels.addWidget(review)
        panels.setChildrenCollapsible(False)

    def _add_actions(self, layout: QVBoxLayout) -> None:
        actions = QHBoxLayout()
        layout.addLayout(actions)
        actions.addStretch()
        preview = QPushButton("Preview plan")
        preview.setObjectName("previewPassage")
        preview.clicked.connect(self._presenter.preview)
        actions.addWidget(preview)
        propose = QPushButton("Ask artist to propose cuts")
        propose.setObjectName("proposeSongBoundaries")
        propose.clicked.connect(self._presenter.propose)
        actions.addWidget(propose)
        self._save_button = QPushButton("Save passage")
        self._save_button.setObjectName("savePassage")
        self._save_button.clicked.connect(self._presenter.save)
        actions.addWidget(self._save_button)

    def reset(self) -> None:
        self._translation.clear()
        self._reference.clear()
        self._text.clear()
        self._ending.setCurrentIndex(0)
        self._verse_end.setChecked(False)
        self._translation.setFocus()

    def _edited(self) -> None:
        self._presenter.edit(
            Source(
                self._translation.text().strip(),
                self._reference.text().strip(),
                self._text.toPlainText(),
                Ending(self._ending.currentText()),
                self._verse_end.isChecked(),
            )
        )

    def _choose_source_endpoint(self, index: int) -> None:
        self._presenter.choose_endpoint(self._source_endpoint.itemData(index))

    def _pin_changed(self, item: QListWidgetItem) -> None:
        position = self._rows[self._cuts.row(item)].position
        if item.checkState().value:
            self._presenter.pin(position)
        else:
            self._presenter.remove(position)

    def _remove_selected(self) -> None:
        self._presenter.remove(self._rows[self._cuts.currentRow()].position)

    def _update_removal(self) -> None:
        index = self._cuts.currentRow()
        row = self._rows[index] if index >= 0 else None
        self._remove.setEnabled(
            self._cuts.isEnabled() and row is not None and (row.pinned or row.proposed)
        )

    def _render(self, view: PassageVm) -> None:
        if view.closed:
            self.window().close()
            return
        self.setEnabled(not view.busy)
        self._save_button.setEnabled(view.save_enabled)
        self._status.setPlainText(view.description)
        self._cuts.setEnabled(view.cuts_enabled)
        self._render_cuts(view.boundaries)
        self._update_removal()
        with QSignalBlocker(self._source_endpoint):
            self._source_endpoint.clear()
            self._source_endpoint.addItem(view.endpoint_prompt)
            for choice in view.endpoints:
                self._source_endpoint.addItem(choice.label, choice.position)
            if view.source_stop is not None:
                self._source_endpoint.setCurrentIndex(
                    self._source_endpoint.findData(view.source_stop)
                )
        self._form.setRowVisible(self._source_endpoint, bool(view.endpoints))

    def _render_cuts(self, rows: tuple[BoundaryRow, ...]) -> None:
        # A policy edit can replace every position without changing the row count.
        positions = tuple(row.position for row in rows)
        with QSignalBlocker(self._cuts):
            if positions != tuple(row.position for row in self._rows):
                self._cuts.clear()
                self._rows = ()
            for index, row in enumerate(rows):
                item = (
                    self._cuts.item(index)
                    if self._rows
                    else QListWidgetItem(self._cuts)
                )
                item.setText(row.label)
                item.setCheckState(
                    Qt.CheckState.Checked if row.pinned else Qt.CheckState.Unchecked
                )
                font = item.font()
                font.setBold(row.proposed)
                item.setFont(font)
            self._rows = rows

    def closeEvent(self, event: QCloseEvent) -> None:
        if self._presenter.request_close():
            self._view_subscription.dispose()
            self._saved_subscription.dispose()
            super().closeEvent(event)
        else:
            event.ignore()


class _Heading(QLabel):
    """Prefer one line of guidance per pane but wrap it on narrow screens."""

    def __init__(self, title: str, guidance: str) -> None:
        super().__init__(f"<b>{title}</b><br>{guidance}")
        self._guidance = guidance
        self.setWordWrap(True)

    def sizeHint(self) -> QSize:
        size = super().sizeHint()
        size.setWidth(self.fontMetrics().horizontalAdvance(self._guidance))
        return size
