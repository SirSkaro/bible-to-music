"""Bind the generation controls to the arrangement editor's snapshot."""

from PySide6.QtCore import QSignalBlocker, Qt
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)

from .arrangement_presenter import ArrangementPresenter
from .generation_presenter import GenerationVm


class GenerationControls:
    def __init__[Song](
        self, layout: QVBoxLayout, presenter: ArrangementPresenter[Song]
    ) -> None:
        self._panel = QWidget()
        layout.addWidget(self._panel)
        panel = QVBoxLayout(self._panel)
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
        self._attempts.valueChanged.connect(presenter.set_attempts)
        row.addWidget(self._attempts)
        self._cap_label = QLabel("Run cap (US cents)")
        row.addWidget(self._cap_label)
        self._cap = QSpinBox()
        self._cap.setObjectName("runCapCents")
        self._cap.setAccessibleName(self._cap_label.text())
        self._cap.setMaximum(2_147_483_647)
        self._cap.valueChanged.connect(presenter.set_cap_cents)
        row.addWidget(self._cap)
        row.addStretch()
        self._generate = QPushButton()
        self._generate.setObjectName("generateTake")
        self._generate.clicked.connect(presenter.generate)
        row.addWidget(self._generate)
        self._automatic = QCheckBox("Review generated recordings automatically")
        self._automatic.setObjectName("automaticReview")
        self._automatic.setToolTip(
            "Local blind listening for each original in this request only. No extra charge."
        )
        self._automatic.toggled.connect(presenter.set_automatic_review)
        panel.addWidget(self._automatic)
        history = QHBoxLayout()
        panel.addLayout(history)
        self._operations = QComboBox()
        self._operations.setObjectName("generationOperation")
        self._operations.setAccessibleName("Generation request")
        self._operations.currentIndexChanged.connect(presenter.select_operation)
        history.addWidget(self._operations)
        self._resume = QPushButton("Resume generation")
        self._resume.setObjectName("resumeGeneration")
        self._resume.clicked.connect(presenter.resume)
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

    def render(self, view: GenerationVm, *, visible: bool) -> None:
        self._panel.setVisible(visible and bool(view.offer))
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
        with QSignalBlocker(self._automatic):
            self._automatic.setChecked(view.automatic_review)
        self._automatic.setEnabled(view.generate_enabled)
        self._generate.setText(view.generate_label)
        self._generate.setEnabled(view.generate_enabled)
        with QSignalBlocker(self._operations):
            self._operations.clear()
            self._operations.addItems(view.operation_labels)
            self._operations.setCurrentIndex(view.selected)
        self._operations.setVisible(bool(view.operation_labels))
        self._progress.setText(view.progress)
        self._progress.setVisible(bool(view.progress))
        self._resume.setVisible(view.can_resume)
        self._status.setText(view.status)
        self._status.setVisible(visible and bool(view.status))
