"""Bind the production objective tab to the approved song editor."""

from PySide6.QtCore import QSignalBlocker, Qt
from PySide6.QtWidgets import (
    QCheckBox,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)

from .arrangement_presenter import ArrangementPresenter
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
        layout.addStretch()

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
        self._status.setText(
            view.error or "Saving starts no work and reserves no funds or attempts."
        )


def _label(layout: QVBoxLayout, name: str) -> QLabel:
    label = QLabel()
    label.setTextFormat(Qt.TextFormat.PlainText)
    label.setObjectName(name)
    label.setWordWrap(True)
    layout.addWidget(label)
    return label
