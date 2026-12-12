"""Preview and save producer-selected song boundaries."""

from collections.abc import Callable, Mapping

from PySide6.QtCore import QSignalBlocker, Qt, Signal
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
    QVBoxLayout,
    QWidget,
)

from bible_music.app.passage_planning.commands import SavePassageCommand
from bible_music.app.passage_planning.errors import (
    InvalidPassagePlan,
    PassageNotFound,
    PassageStorageError,
)
from bible_music.app.passage_planning.ports.inbound import (
    PreviewPassagePort,
    SavePassagePort,
)
from bible_music.app.passage_planning.queries import PreviewPassageQuery
from bible_music.app.passage_planning.views import (
    BoundaryConflictKindView,
    BoundaryConflictView,
    PassagePlanPreviewView,
    ScriptureRangeView,
    SongBoundaryView,
)
from bible_music.domain.passage_plan import PermittedEnding, SongBoundaryPolicy

_ENDINGS = (
    ("Sentence endings", PermittedEnding.SENTENCE),
    ("Sentence endings or semicolons", PermittedEnding.SENTENCE_OR_SEMICOLON),
    ("Any whole word", PermittedEnding.ANY_WORD),
)


class PassagePlanner(QWidget):
    saved = Signal(object)
    cancelled = Signal()

    def __init__(
        self,
        preview: PreviewPassagePort,
        save: SavePassagePort,
        editions: Mapping[str, str],
        range_label: Callable[[ScriptureRangeView], str],
    ) -> None:
        super().__init__()
        self._preview = preview
        self._save = save
        self._range_label = range_label
        layout = QVBoxLayout(self)
        back = QPushButton("Back to Passages")
        back.clicked.connect(self.cancelled)
        layout.addWidget(back, alignment=Qt.AlignmentFlag.AlignLeft)
        layout.addWidget(QLabel("New passage"))
        form = QFormLayout()
        layout.addLayout(form)
        self._edition = QComboBox()
        self._edition.setObjectName("scriptureEdition")
        for identity, label in editions.items():
            self._edition.addItem(label, identity)
        form.addRow("Bible edition", self._edition)
        self._reference = QLineEdit()
        self._reference.setObjectName("scriptureReference")
        self._reference.setPlaceholderText("Titus 1:1–4")
        form.addRow("Scripture range", self._reference)
        self._ending = QComboBox()
        self._ending.setObjectName("permittedEnding")
        self._ending.addItems([label for label, _ in _ENDINGS])
        form.addRow("Permitted endings", self._ending)
        self._verse_end = QCheckBox("Require a verse ending")
        form.addRow(self._verse_end)
        self._cuts = QListWidget()
        self._cuts.setObjectName("songBoundaries")
        self._cuts.setAccessibleName("Pinned song boundaries")
        self._cuts.setWordWrap(True)
        self._cuts.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        layout.addWidget(QLabel("Check a boundary to pin a song cut."))
        layout.addWidget(self._cuts)
        self._status = QPlainTextEdit()
        self._status.setObjectName("passagePreviewStatus")
        self._status.setAccessibleName("Passage plan preview")
        self._status.setReadOnly(True)
        layout.addWidget(self._status)
        self._add_actions(layout)
        self._reference.textChanged.connect(self._source_changed)
        self._edition.currentIndexChanged.connect(self._source_changed)
        self._ending.currentIndexChanged.connect(self._invalidate_preview)
        self._verse_end.toggled.connect(self._invalidate_preview)
        self._cuts.itemChanged.connect(self._invalidate_preview)
        self._reference.returnPressed.connect(self._preview_plan)

    def _add_actions(self, layout: QVBoxLayout) -> None:
        actions = QHBoxLayout()
        layout.addLayout(actions)
        actions.addStretch()
        preview = QPushButton("Preview plan")
        preview.setObjectName("previewPassage")
        preview.clicked.connect(self._preview_plan)
        actions.addWidget(preview)
        self._save_button = QPushButton("Save passage")
        self._save_button.setObjectName("savePassage")
        self._save_button.clicked.connect(self._save_plan)
        self._save_button.setEnabled(False)
        actions.addWidget(self._save_button)

    def reset(self) -> None:
        self._reference.clear()
        self._ending.setCurrentIndex(0)
        self._verse_end.setChecked(False)
        self._source_changed()
        self._status.clear()
        self._reference.setFocus()

    def _source_changed(self) -> None:
        self._cuts.clear()
        self._invalidate_preview()

    def _invalidate_preview(self) -> None:
        self._save_button.setEnabled(False)
        self._status.setPlainText("Preview the plan to apply these choices.")

    def _choices(self) -> SavePassageCommand:
        pins = frozenset(
            item.data(Qt.ItemDataRole.UserRole)
            for item in (self._cuts.item(index) for index in range(self._cuts.count()))
            if item.checkState().value
        )
        return SavePassageCommand(
            self._edition.currentData(),
            self._reference.text().strip(),
            SongBoundaryPolicy(
                _ENDINGS[self._ending.currentIndex()][1], self._verse_end.isChecked()
            ),
            pins,
        )

    def _preview_plan(self) -> None:
        choices = self._choices()
        if not choices.reference:
            self._status.setPlainText("Enter a Scripture range.")
            return
        try:
            preview = self._preview(
                PreviewPassageQuery(
                    choices.edition_id,
                    choices.reference,
                    "preview",
                    choices.policy,
                    choices.pins,
                )
            )
        except PassageNotFound as error:
            self._status.setPlainText(str(error))
            return
        self._render_preview(preview)

    def _render_preview(self, preview: PassagePlanPreviewView) -> None:
        positions = {cut.position: _boundary_label(cut) for cut in preview.legal_cuts}
        for conflict in preview.conflicts:
            if conflict.position in preview.pins:
                positions[conflict.position] = (
                    f"Unavailable · {_conflict_location(conflict)}"
                )
        with QSignalBlocker(self._cuts):
            self._cuts.clear()
            for position, label in sorted(positions.items()):
                item = QListWidgetItem(label)
                item.setData(Qt.ItemDataRole.UserRole, position)
                item.setCheckState(
                    Qt.CheckState.Checked
                    if position in preview.pins
                    else Qt.CheckState.Unchecked
                )
                self._cuts.addItem(item)
        self._save_button.setEnabled(not preview.conflicts)
        if preview.conflicts:
            self._status.setPlainText("\n".join(map(_conflict_text, preview.conflicts)))
        else:
            self._status.setPlainText(
                "\n".join(map(self._range_label, preview.song_passages))
            )

    def _save_plan(self) -> None:
        try:
            saved = self._save(self._choices())
        except InvalidPassagePlan:
            self._preview_plan()
        except (PassageNotFound, PassageStorageError) as error:
            self._status.setPlainText(str(error))
        else:
            self.saved.emit(saved)


def _boundary_label(cut: SongBoundaryView) -> str:
    following = f" · before {cut.after.text} ({cut.after.verse})" if cut.after else ""
    return (
        f"After {cut.before.text} ({cut.before.verse}){following} · word {cut.position}"
    )


def _conflict_location(conflict: BoundaryConflictView) -> str:
    if conflict.boundary is None:
        return f"word {conflict.position}"
    return _boundary_label(conflict.boundary)


def _conflict_text(conflict: BoundaryConflictView) -> str:
    match conflict.kind:
        case BoundaryConflictKindView.SOURCE_END:
            subject = "Source endpoint"
            guidance = _source_endpoint_alternative(conflict.legal_alternatives)
        case _:
            subject = "Pinned cut"
            guidance = "Choose one of the available boundaries above."
    message = f"{subject} conflicts with the permitted endings. {_conflict_location(conflict)}."
    return f"{message} {guidance if conflict.legal_alternatives else 'No legal alternatives under these rules.'}"


def _source_endpoint_alternative(alternatives: tuple[SongBoundaryView, ...]) -> str:
    if not alternatives:
        return ""
    last = _boundary_label(alternatives[-1]).removeprefix("After ")
    return f"Try ending the source after {last}."
