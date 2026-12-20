"""Creative direction and inspection of one saved song passage."""

from contextlib import ExitStack

from PySide6.QtCore import QSignalBlocker, Qt, Signal
from PySide6.QtGui import QCloseEvent
from PySide6.QtWidgets import (
    QComboBox,
    QFormLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPlainTextEdit,
    QPushButton,
    QSpinBox,
    QStackedWidget,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from bible_music.domain.creative_direction import Authority, Latitude, Structure
from bible_music.domain.scripture import SongPassage

from .arrangement_presenter import ArrangementPresenter, ArrangementVm, Directions


class ArrangementEditor(QWidget):
    back = Signal()

    def __init__(self, presenter: ArrangementPresenter[SongPassage]) -> None:
        super().__init__()
        self._presenter = presenter
        layout = QVBoxLayout(self)
        self._add_song(layout)
        self._add_directions(layout)
        self._add_preview(layout)
        self._add_generation(layout)
        self._choices = (
            self._structure_authority,
            self._genre_authority,
            self._prompt_authority,
            self._structure,
            self._latitude,
        )
        self._texts = (self._refrain, self._guidance, self._genre, self._prompt)
        for choice in self._choices:
            choice.currentTextChanged.connect(self._edited)
        for field in self._texts:
            field.textChanged.connect(self._edited)
        self._subscription = presenter.vm.subscribe(self._render)
        self.destroyed.connect(self._subscription.dispose)

    def _add_song(self, layout: QVBoxLayout) -> None:
        heading = QHBoxLayout()
        layout.addLayout(heading)
        back = QPushButton("Back to song passages")
        back.setObjectName("backToSongPassages")
        back.clicked.connect(self.back)
        heading.addWidget(back)
        self._heading = QLabel()
        self._heading.setTextFormat(Qt.TextFormat.PlainText)
        heading.addWidget(self._heading)
        heading.addStretch()
        self._source = QPlainTextEdit()
        self._source.setObjectName("arrangedSongText")
        self._source.setReadOnly(True)
        self._source.setAccessibleName("Song passage text")
        self._source.setMaximumHeight(self._source.minimumSizeHint().height())
        layout.addWidget(self._source)

    def _add_directions(self, layout: QVBoxLayout) -> None:
        form = QFormLayout()
        layout.addLayout(form)
        self._add_structure(form)
        self._genre = QLineEdit()
        self._genre.setObjectName("genreDirection")
        self._genre_authority = _authority(form, "Genre", self._genre)
        self._prompt = QPlainTextEdit()
        self._prompt.setObjectName("promptDirection")
        self._prompt.setPlaceholderText(
            "In a fixed prompt, a separate “Genre:” or “Structure:” line fixes that choice too."
        )
        self._prompt.setMaximumHeight(self._prompt.minimumSizeHint().height())
        self._prompt_authority = _authority(form, "Prompt", self._prompt)
        self._latitude = QComboBox()
        self._latitude.setObjectName("creativeLatitude")
        self._latitude.addItems(list(Latitude))
        form.addRow("Creative latitude", self._latitude)
        self._refrain = QLineEdit()
        self._refrain.setObjectName("authorizedRefrain")
        self._refrain.setPlaceholderText(
            "Optional · Authorize these extra words once at the end"
        )
        form.addRow("Shared refrain", self._refrain)

    def _add_structure(self, form: QFormLayout) -> None:
        self._structure = QComboBox()
        self._structure.setObjectName("fixedStructure")
        self._structure.setAccessibleName("Fixed structure")
        self._structure.addItems(list(Structure))
        self._guidance = QLineEdit()
        self._guidance.setObjectName("structureGuidance")
        self._guidance.setAccessibleName("Structure guidance")
        self._guidance.setPlaceholderText("Describe how the song should unfold")
        self._structure_stack = QStackedWidget()
        self._structure_fields = {
            Authority.FIXED: self._structure,
            Authority.GUIDED: self._guidance,
            Authority.DELEGATED: QLabel("Artist chooses the structure"),
        }
        for field in self._structure_fields.values():
            self._structure_stack.addWidget(field)
        self._structure_authority = _authority(form, "Structure", self._structure_stack)

    def _add_preview(self, layout: QVBoxLayout) -> None:
        self._description = QPlainTextEdit()
        self._description.setObjectName("arrangementPreview")
        self._description.setAccessibleName("Expected performance")
        self._description.setPlaceholderText(
            "Preview the arrangement to inspect the prompt, sections and voices."
        )
        self._description.setReadOnly(True)
        self._details = QTabWidget()
        self._details.setObjectName("arrangementDetails")
        self._details.addTab(self._description, "Arrangement")
        self._request = QPlainTextEdit()
        self._request.setObjectName("requestPreview")
        self._request.setReadOnly(True)
        self._details.addTab(self._request, "Request preview")
        self._details.currentChanged.connect(
            lambda: self._presenter.inspect_request(
                self._details.currentWidget() is self._request
            )
        )
        layout.addWidget(self._details)
        buttons = QHBoxLayout()
        layout.addLayout(buttons)
        buttons.addStretch()
        self._preview = QPushButton("Preview arrangement")
        self._preview.setObjectName("previewArrangement")
        self._preview.clicked.connect(self._presenter.preview)
        buttons.addWidget(self._preview)
        self._approve_button = QPushButton("Approve arrangement")
        self._approve_button.setObjectName("approveArrangement")
        self._approve_button.clicked.connect(self._presenter.approve)
        buttons.addWidget(self._approve_button)

    def _add_generation(self, layout: QVBoxLayout) -> None:
        self._generation = QWidget()
        layout.addWidget(self._generation)
        panel = QVBoxLayout(self._generation)
        self._speech = QLabel(
            "Offline speech · One voice reads all lines in order. Music, prompt and simultaneous voices are not performed."
        )
        panel.addWidget(self._speech)
        self._offer = QLabel()
        self._offer.setObjectName("generationOffer")
        self._offer.setTextFormat(Qt.TextFormat.PlainText)
        self._offer.setWordWrap(True)
        panel.addWidget(self._offer)
        row = QHBoxLayout()
        panel.addLayout(row)
        row.addWidget(QLabel("Attempts per song in this plan"))
        self._attempts = QSpinBox()
        self._attempts.setObjectName("attemptsPerSong")
        self._attempts.setAccessibleName("Attempts per song in this plan")
        self._attempts.setMinimum(1)
        self._attempts.valueChanged.connect(self._presenter.set_attempts)
        row.addWidget(self._attempts)
        self._cap_label = QLabel("Run cap (US cents)")
        row.addWidget(self._cap_label)
        self._cap = QSpinBox()
        self._cap.setObjectName("runCapCents")
        self._cap.setAccessibleName(self._cap_label.text())
        self._cap.setMaximum(2_147_483_647)
        self._cap.valueChanged.connect(self._presenter.set_cap_cents)
        row.addWidget(self._cap)
        row.addStretch()
        self._generate = QPushButton()
        self._generate.setObjectName("generateTake")
        self._generate.clicked.connect(self._presenter.generate)
        row.addWidget(self._generate)
        history = QHBoxLayout()
        panel.addLayout(history)
        self._operations = QComboBox()
        self._operations.setObjectName("generationOperation")
        self._operations.setAccessibleName("Generation request")
        self._operations.currentIndexChanged.connect(self._show_progress)
        history.addWidget(self._operations)
        self._resume = QPushButton("Resume generation")
        self._resume.setObjectName("resumeGeneration")
        self._resume.clicked.connect(
            lambda: self._presenter.resume(self._operations.currentIndex())
        )
        history.addWidget(self._resume)
        self._progress = QLabel()
        self._progress.setObjectName("generationProgress")
        self._progress.setWordWrap(True)
        self._progress.setTextFormat(Qt.TextFormat.PlainText)
        panel.addWidget(self._progress)
        self._status = QLabel()
        self._status.setObjectName("generationStatus")
        self._status.setTextFormat(Qt.TextFormat.PlainText)
        self._status.setWordWrap(True)
        layout.addWidget(self._status)

    def open_song(self, song: SongPassage, heading: str, text: str) -> None:
        if self._presenter.open_song(song):
            self._heading.setText(heading)
            self._source.setPlainText(text)

    def _edited(self) -> None:
        self._presenter.edit(self._directions())

    def _directions(self) -> Directions:
        # Qt's toPlainText converts nonbreaking spaces inside a fixed prompt.
        prompt = self._prompt.document().toRawText().replace("\u2029", "\n")
        return Directions(
            structure_authority=self._structure_authority.currentText(),
            fixed_structure=self._structure.currentText(),
            guidance=self._guidance.text(),
            genre_authority=self._genre_authority.currentText(),
            genre=self._genre.text(),
            prompt_authority=self._prompt_authority.currentText(),
            prompt=prompt,
            latitude=self._latitude.currentText(),
            refrain=self._refrain.text(),
        )

    def _render(self, view: ArrangementVm) -> None:
        if view.closed:
            self.window().close()
            return
        self.setEnabled(not view.busy)
        if view.directions != self._directions():
            self._restore(view.directions)
        self._structure_stack.setCurrentWidget(
            self._structure_fields[view.directions.structure_authority]
        )
        self._structure_stack.setEnabled(view.structure_enabled)
        self._genre.setEnabled(view.genre_enabled)
        self._prompt.setEnabled(view.prompt_enabled)
        self._description.setPlainText(view.description)
        self._preview.setEnabled(view.preview_enabled)
        self._approve_button.setEnabled(view.approve_enabled)
        self._generation.setVisible(bool(view.offer))
        self._request.setPlainText(view.request_preview)
        with QSignalBlocker(self._details):
            self._details.setTabVisible(
                self._details.indexOf(self._request), bool(view.request_preview)
            )
            self._details.setCurrentWidget(
                self._request if view.inspecting else self._description
            )
        self._details.tabBar().setVisible(bool(view.request_preview))
        self._speech.setVisible(view.speech_available)
        self._offer.setText(view.offer)
        with QSignalBlocker(self._attempts):
            self._attempts.setValue(view.attempts)
        self._attempts.setEnabled(view.limits_editable)
        self._cap_label.setVisible(view.limits_editable)
        self._cap.setVisible(view.limits_editable)
        self._cap.setEnabled(view.limits_editable)
        with QSignalBlocker(self._cap):
            self._cap.setValue(view.proposed_cap_cents)
        self._generate.setText(view.generate_label)
        self._generate.setEnabled(view.generate_enabled)
        self._render_operations(view)
        self._status.setText(view.generation_status)
        self._status.setVisible(bool(view.generation_status))

    def _render_operations(self, view: ArrangementVm) -> None:
        previous = self._operations.currentIndex()
        selected = len(view.operations) - 1
        reopening = not self._operations.count()
        if len(view.operations) == self._operations.count():
            selected = previous
        with QSignalBlocker(self._operations):
            self._operations.clear()
            for index, operation in enumerate(view.operations):
                label = "Outstanding" if operation.outstanding else "Finished"
                self._operations.addItem(
                    f"{label} · Request {operation.operation_id}", operation
                )
                if reopening and operation.outstanding:
                    selected = index
            self._operations.setCurrentIndex(selected)
        self._operations.setVisible(bool(view.operations))
        self._show_progress(selected)

    def _show_progress(self, index: int) -> None:
        operation = self._operations.itemData(index)
        self._progress.setText(operation.description if operation else "")
        self._progress.setVisible(bool(operation))
        self._resume.setVisible(bool(operation and operation.outstanding))

    def _restore(self, fields: Directions) -> None:
        with ExitStack() as blockers:
            for widget in (*self._choices, *self._texts):
                blockers.enter_context(QSignalBlocker(widget))
            self._structure_authority.setCurrentText(fields.structure_authority)
            self._structure.setCurrentText(fields.fixed_structure)
            self._guidance.setText(fields.guidance)
            self._genre_authority.setCurrentText(fields.genre_authority)
            self._genre.setText(fields.genre)
            self._prompt_authority.setCurrentText(fields.prompt_authority)
            self._prompt.setPlainText(fields.prompt)
            self._latitude.setCurrentText(fields.latitude)
            self._refrain.setText(fields.refrain)

    def closeEvent(self, event: QCloseEvent) -> None:
        if self._presenter.request_close():
            self._subscription.dispose()
            super().closeEvent(event)
        else:
            event.ignore()


def _authority(form: QFormLayout, role: str, editor: QWidget) -> QComboBox:
    layout = QHBoxLayout()
    form.addRow(role, layout)
    choice = QComboBox()
    choice.setObjectName(f"{role.lower()}Authority")
    choice.setAccessibleName(f"{role} authority")
    choice.addItems(list(Authority))
    editor.setAccessibleName(f"{role} direction")
    layout.addWidget(choice)
    layout.addWidget(editor)
    return choice
