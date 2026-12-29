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
    QStackedWidget,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from bible_music.domain.creative_direction import Authority, Latitude, Structure
from bible_music.domain.scripture import SongPassage

from .arrangement_presenter import ArrangementPresenter, ArrangementVm, Directions
from .generation_controls import GenerationControls
from .objective_controls import ObjectiveControls


class ArrangementEditor(QWidget):
    back = Signal()

    def __init__(self, presenter: ArrangementPresenter[SongPassage]) -> None:
        super().__init__()
        self._presenter = presenter
        layout = QVBoxLayout(self)
        self._add_song(layout)
        self._add_directions(layout)
        self._add_preview(layout)
        self._generation = GenerationControls(layout, presenter)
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
        self._objective = ObjectiveControls(self._presenter)
        self._details.addTab(self._objective, "Production objective")
        self._details.currentChanged.connect(self._select_detail)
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

    def _select_detail(self) -> None:
        current = self._details.currentWidget()
        if current is self._objective:
            self._presenter.open_objective()
        else:
            self._presenter.inspect_request(current is self._request)

    def open_song(self, song: SongPassage, heading: str, text: str) -> None:
        if self._presenter.open_song(song):
            self._heading.setText(heading)
            self._source.setPlainText(text)

    def _edited(self) -> None:
        self._presenter.edit(self._directions())

    def _directions(self) -> Directions:
        prompt = _raw_text(self._prompt)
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
        _show_text(self._description, view.description)
        self._preview.setEnabled(view.preview_enabled)
        self._approve_button.setEnabled(view.approve_enabled)
        _show_text(self._request, view.generation.request_preview)
        with QSignalBlocker(self._details):
            self._details.setTabVisible(
                self._details.indexOf(self._request),
                bool(view.generation.request_preview),
            )
            self._details.setTabVisible(
                self._details.indexOf(self._objective), view.objective_available
            )
            if view.objective:
                self._objective.render(view.objective)
                self._details.setCurrentWidget(self._objective)
            else:
                self._details.setCurrentWidget(
                    self._request if view.generation.inspecting else self._description
                )
        self._details.tabBar().setVisible(view.objective_available)
        self._generation.render(view.generation, visible=view.objective is None)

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


def _raw_text(editor: QPlainTextEdit) -> str:
    # Qt's toPlainText converts nonbreaking spaces inside a fixed prompt.
    return editor.document().toRawText().replace("\u2029", "\n")


def _show_text(editor: QPlainTextEdit, text: str) -> None:
    if _raw_text(editor) != text:
        editor.setPlainText(text)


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
