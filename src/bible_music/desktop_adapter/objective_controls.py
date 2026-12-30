"""Bind the production objective tab to the approved song editor."""

from PySide6.QtCore import QSignalBlocker, Qt
from PySide6.QtWidgets import (
    QCheckBox,
    QHBoxLayout,
    QLabel,
    QPlainTextEdit,
    QPushButton,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)

from .arrangement_presenter import ArrangementPresenter
from .arrangement_text import show_text
from .objective_presenter import ObjectiveVm


class ObjectiveControls(QWidget):
    def __init__[Song](self, presenter: ArrangementPresenter[Song]) -> None:
        super().__init__()
        layout = QVBoxLayout(self)
        self._saved = _label(layout, "savedObjective")
        self._terms = _label(layout, "objectiveTerms")
        row = QHBoxLayout()
        layout.addLayout(row)
        row.addWidget(QLabel("Performances"))
        self._count = QSpinBox()
        self._count.setObjectName("objectiveCount")
        self._count.setAccessibleName("Performances in the batch")
        self._count.setRange(1, 2_147_483_647)
        row.addWidget(self._count)
        self._review = QCheckBox("Automatic blind review")
        self._review.setObjectName("objectiveReview")
        row.addWidget(self._review)
        row.addStretch()
        self._save = QPushButton()
        self._save.setObjectName("saveObjective")
        row.addWidget(self._save)
        self._save.clicked.connect(presenter.save_objective)
        self._status = _label(layout, "objectiveStatus")
        self._authority = _label(layout, "batchAuthority")
        self._preview = QPlainTextEdit()
        self._preview.setObjectName("batchPreview")
        self._preview.setReadOnly(True)
        self._preview.setAccessibleName("Request for each batch submission")
        layout.addWidget(self._preview)
        self._commission = QPushButton()
        self._commission.setObjectName("commissionRequest")
        self._commission.clicked.connect(presenter.commission)
        layout.addWidget(self._commission)

        def edit() -> None:
            presenter.edit_objective(self._count.value(), self._review.isChecked())

        self._count.valueChanged.connect(edit)
        self._review.toggled.connect(edit)

    def render(self, view: ObjectiveVm) -> None:
        self._saved.setText(f"Saved objective · {view.saved}")
        self._saved.setVisible(bool(view.saved))
        self._terms.setText(f"{view.arrangement}\nGenerator · {view.generator}")
        self._terms.setVisible(bool(view.generator))
        with QSignalBlocker(self._count), QSignalBlocker(self._review):
            self._count.setValue(view.count)
            self._review.setChecked(view.automatic_review)
        self._count.setEnabled(bool(view.generator))
        self._review.setEnabled(bool(view.generator))
        self._save.setText("Save new objective" if view.saved else "Save objective")
        self._save.setEnabled(view.can_save)
        notice = "Saving starts no work and reserves no funds or attempts."
        if view.can_save and view.saved:
            notice = "Saving replaces the current objective and ends its authority for new requests. Existing work continues."
        self._status.setText(view.error or notice)
        self._authority.setText(view.authority)
        self._authority.setVisible(bool(view.authority))
        self._preview.setVisible(bool(view.preview))
        show_text(self._preview, view.preview)
        self._commission.setVisible(bool(view.authority))
        self._commission.setText(view.action)
        self._commission.setEnabled(view.can_commission)


def _label(layout: QVBoxLayout, name: str) -> QLabel:
    label = QLabel()
    label.setTextFormat(Qt.TextFormat.PlainText)
    label.setObjectName(name)
    label.setWordWrap(True)
    layout.addWidget(label)
    return label
