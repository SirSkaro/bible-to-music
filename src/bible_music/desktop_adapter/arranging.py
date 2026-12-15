"""Creative direction and inspection of one saved song passage."""

from typing import NamedTuple

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QComboBox,
    QFormLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPlainTextEdit,
    QPushButton,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from bible_music.app.arranging.commands import (
    ApproveArrangementCommand,
    PreviewArrangementCommand,
)
from bible_music.app.arranging.errors import ArrangementStorageError
from bible_music.app.arranging.ports.inbound import (
    ApproveArrangementPort,
    LatestArrangementPort,
    PreviewArrangementPort,
)
from bible_music.app.arranging.queries import LatestArrangementQuery
from bible_music.app.arranging.views import ArrangementView
from bible_music.domain.creative_direction import (
    Authority,
    Direction,
    Latitude,
    ProducerBrief,
    Structure,
)
from bible_music.domain.scripture import SongPassage


class ArrangementActions(NamedTuple):
    preview: PreviewArrangementPort
    approve: ApproveArrangementPort
    latest: LatestArrangementPort


class ArrangementEditor(QWidget):
    back = Signal()

    def __init__(self, actions: ArrangementActions) -> None:
        super().__init__()
        self._actions = actions
        self._song: SongPassage
        self._preview_id = ""
        layout = QVBoxLayout(self)
        self._add_song(layout)
        self._add_directions(layout)
        self._add_preview(layout)
        self._watch_directions()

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
        structure = QStackedWidget()
        fields = {
            Authority.FIXED: self._structure,
            Authority.GUIDED: self._guidance,
            Authority.DELEGATED: QLabel("Artist chooses the structure"),
        }
        for field in fields.values():
            structure.addWidget(field)
        self._structure_authority = _authority(form, "Structure", structure)
        self._structure_authority.currentTextChanged.connect(
            lambda authority: structure.setCurrentWidget(fields[Authority(authority)])
        )

    def _add_preview(self, layout: QVBoxLayout) -> None:
        self._description = QPlainTextEdit()
        self._description.setObjectName("arrangementPreview")
        self._description.setAccessibleName("Expected performance")
        self._description.setPlaceholderText(
            "Preview the arrangement to inspect the prompt, sections and voices."
        )
        self._description.setReadOnly(True)
        layout.addWidget(self._description)
        buttons = QHBoxLayout()
        layout.addLayout(buttons)
        buttons.addStretch()
        preview = QPushButton("Preview arrangement")
        preview.setObjectName("previewArrangement")
        preview.clicked.connect(self._preview)
        buttons.addWidget(preview)
        self._approve_button = QPushButton("Approve arrangement")
        self._approve_button.setObjectName("approveArrangement")
        self._approve_button.clicked.connect(self._approve)
        buttons.addWidget(self._approve_button)

    def _watch_directions(self) -> None:
        for choice in (
            self._structure_authority,
            self._genre_authority,
            self._prompt_authority,
            self._structure,
            self._latitude,
        ):
            choice.currentTextChanged.connect(self._invalidate)
        self._refrain.textChanged.connect(self._invalidate)
        self._guidance.textChanged.connect(self._invalidate)
        self._genre.textChanged.connect(self._invalidate)
        self._prompt.textChanged.connect(self._invalidate)

    def open_song(self, song: SongPassage, heading: str, text: str) -> None:
        self._song = song
        self._heading.setText(heading)
        self._source.setPlainText(text)
        self._invalidate()
        self._structure_authority.setCurrentText(Authority.DELEGATED)
        self._structure.setCurrentText(Structure.VERSE)
        self._guidance.clear()
        self._genre_authority.setCurrentText(Authority.DELEGATED)
        self._genre.clear()
        self._prompt_authority.setCurrentText(Authority.DELEGATED)
        self._prompt.clear()
        self._latitude.setCurrentText(Latitude.BALANCED)
        self._refrain.clear()
        try:
            latest = self._actions.latest(LatestArrangementQuery(song)).arrangement
        except (ValueError, ArrangementStorageError) as error:
            self._description.setPlainText(str(error))
            return
        if latest is not None:
            self._restore(latest)

    def _restore(self, approved: ArrangementView) -> None:
        brief = approved.brief
        self._structure_authority.setCurrentText(brief.structure.authority)
        match brief.structure.authority:
            case Authority.GUIDED:
                self._guidance.setText(brief.structure.text)
            case Authority.FIXED:
                self._structure.setCurrentText(approved.structure)
        self._genre_authority.setCurrentText(brief.genre.authority)
        self._genre.setText(brief.genre.text)
        self._prompt_authority.setCurrentText(brief.prompt.authority)
        self._prompt.setPlainText(brief.prompt.text)
        self._latitude.setCurrentText(brief.latitude)
        self._refrain.setText(brief.refrain)
        self._describe("Approved", approved)

    def _invalidate(self) -> None:
        self._approve_button.setEnabled(False)
        self._preview_id = ""
        self._description.clear()

    def _brief(self) -> ProducerBrief:
        # Qt's toPlainText converts nonbreaking spaces inside a fixed prompt.
        prompt = self._prompt.document().toRawText().replace("\u2029", "\n")
        match Authority(self._structure_authority.currentText()):
            case Authority.GUIDED:
                structure = Direction(Authority.GUIDED, self._guidance.text())
            case Authority.FIXED:
                structure = Direction(Authority.FIXED, self._structure.currentText())
            case Authority.DELEGATED:
                structure = Direction(Authority.DELEGATED)
        return ProducerBrief(
            structure,
            _direction(self._genre_authority, self._genre.text()),
            _direction(self._prompt_authority, prompt),
            Latitude(self._latitude.currentText()),
            self._refrain.text(),
        )

    def _preview(self) -> None:
        self._invalidate()
        try:
            result = self._actions.preview(
                PreviewArrangementCommand(self._song, self._brief())
            )
        except (ValueError, ArrangementStorageError) as error:
            self._description.setPlainText(str(error))
            return
        self._preview_id = result.arrangement_id
        self._describe("Proposed", result)
        self._approve_button.setEnabled(True)

    def _approve(self) -> None:
        command = ApproveArrangementCommand(self._song, self._preview_id)
        self._invalidate()
        try:
            result = self._actions.approve(command)
        except (ValueError, ArrangementStorageError) as error:
            self._description.setPlainText(str(error))
            return
        self._describe("Approved", result)

    def _describe(self, state: str, arrangement: ArrangementView) -> None:
        lines = [
            f"{state} arrangement · {arrangement.arrangement_id} · revision {arrangement.revision}",
            f"Structure · {arrangement.structure}",
            f"Genre · {arrangement.genre}",
            f"Prompt · {arrangement.prompt}",
        ]
        for number, line in enumerate(arrangement.placements, start=1):
            origin = line.origin
            if line.start is not None:
                first = line.start + 1
                span = (
                    f"word {first}"
                    if first == line.stop
                    else f"words {first}–{line.stop}"
                )
                origin += f" · {span}"
            if line.overlaps_with is not None:
                origin += f" · overlaps {line.overlaps_with + 1}"
            lines.append(f"\n{number}. {line.section} · {line.voice} · {origin}")
            lines.append(line.text)
        self._description.setPlainText("\n".join(lines))


def _authority(form: QFormLayout, role: str, editor: QWidget) -> QComboBox:
    layout = QHBoxLayout()
    form.addRow(role, layout)
    choice = QComboBox()
    choice.setObjectName(f"{role.lower()}Authority")
    choice.setAccessibleName(f"{role} authority")
    choice.addItems(list(Authority))
    choice.currentTextChanged.connect(
        lambda authority: editor.setEnabled(
            Authority(authority) in (Authority.FIXED, Authority.GUIDED)
        )
    )
    editor.setAccessibleName(f"{role} direction")
    layout.addWidget(choice)
    layout.addWidget(editor)
    return choice


def _direction(choice: QComboBox, text: str) -> Direction:
    authority = Authority(choice.currentText())
    match authority:
        case Authority.DELEGATED:
            return Direction(authority)
        case _:
            return Direction(authority, text)
