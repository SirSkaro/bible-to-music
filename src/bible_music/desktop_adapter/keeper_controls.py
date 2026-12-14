"""Present rubric review, finalist audition and keeper selection controls."""

from collections.abc import Callable
from typing import Optional

from PySide6.QtCore import QSignalBlocker, Qt
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QFileDialog,
    QFormLayout,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QPlainTextEdit,
    QPushButton,
    QScrollArea,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)

from .keeper_presenter import KeeperPaneVm, KeeperPresenter
from .take_review_gateway_contract import Rubric, RubricJudgment


class KeeperControls(QScrollArea):
    def __init__(
        self, presenter: KeeperPresenter, clean_up: Callable[[], None]
    ) -> None:
        super().__init__()
        self._presenter = presenter
        self._rubrics: tuple[Rubric, ...] = ()
        self._finalist_labels: tuple[str, ...] = ()
        self._audio_reference: Optional[tuple[str, str]] = None
        self.setObjectName("keeperControls")
        self.setAccessibleName("Keeper selection")
        self.setWidgetResizable(True)
        panel = QWidget()
        layout = QHBoxLayout(panel)
        layout.addWidget(self._review_controls())
        layout.addWidget(self._finalist_controls())
        self._cleanup.clicked.connect(clean_up)
        self.setWidget(panel)

    def _review_controls(self) -> QGroupBox:
        box = QGroupBox("Producer rubric review")
        layout = QVBoxLayout(box)
        self._saved_rubrics = QComboBox()
        self._saved_rubrics.setObjectName("savedRubrics")
        self._saved_rubrics.setAccessibleName("Saved rubrics")
        self._saved_rubrics.addItem("Use a saved rubric revision…")
        self._saved_rubrics.currentIndexChanged.connect(self._use_saved_rubric)
        layout.addWidget(self._saved_rubrics)

        form = QFormLayout()
        layout.addLayout(form)
        self._rubric_name = _field("Rubric name", "rubricName")
        self._rubric_revision = _field("Rubric revision", "rubricRevision")
        self._criteria = _editor("Criteria", "rubricCriteria")
        self._reason = _editor("Reason", "rubricReason")
        form.addRow("Rubric name", self._rubric_name)
        form.addRow("Revision", self._rubric_revision)
        form.addRow("Criteria", self._criteria)

        result = QHBoxLayout()
        self._eligible = QCheckBox("Eligible")
        self._eligible.setObjectName("rubricEligible")
        self._eligible.toggled.connect(self._toggle_score)
        result.addWidget(self._eligible)
        self._score = QSpinBox()
        self._score.setObjectName("rubricScore")
        self._score.setAccessibleName("Score out of 100")
        self._score.setRange(0, 100)
        self._score.setSuffix("/100")
        result.addWidget(self._score)
        form.addRow("Judgment", result)
        form.addRow("Reason", self._reason)

        self._full_mix_heard = QCheckBox("I heard the full mix")
        self._full_mix_heard.setObjectName("fullMixAuditioned")
        self._joins_heard = QCheckBox("I heard the repair joins")
        self._joins_heard.setObjectName("repairJoinsAuditioned")
        self._cite_blind = QCheckBox("Cite the open blind review")
        self._cite_blind.setObjectName("citeBlindReview")
        layout.addWidget(self._full_mix_heard)
        layout.addWidget(self._joins_heard)
        layout.addWidget(self._cite_blind)
        self._record_review = _button("Save rubric review", "recordRubricReview")
        self._record_review.clicked.connect(self._save_review)
        layout.addWidget(self._record_review)
        return box

    def _finalist_controls(self) -> QGroupBox:
        box = QGroupBox("Finalists")
        layout = QVBoxLayout(box)
        compare = QHBoxLayout()
        self._count = QSpinBox()
        self._count.setObjectName("finalistCount")
        self._count.setAccessibleName("Number of finalists")
        self._count.setRange(1, 2_147_483_647)
        self._count.setValue(3)
        compare.addWidget(QLabel("Finalists to show"))
        compare.addWidget(self._count)
        self._compare = _button("Compare finalists", "compareFinalists")
        self._compare.clicked.connect(self._compare_finalists)
        compare.addWidget(self._compare)
        layout.addLayout(compare)
        self._finalist_rubric = _plain_label()
        self._finalist_rubric.setObjectName("finalistRubric")
        layout.addWidget(self._finalist_rubric)
        self._finalists = QListWidget()
        self._finalists.setObjectName("finalistList")
        self._finalists.setAccessibleName("Ranked finalists")
        self._finalists.currentRowChanged.connect(self._presenter.select_finalist)
        layout.addWidget(self._finalists)
        self._evidence = _plain_label()
        layout.addWidget(self._evidence)
        actions = QHBoxLayout()
        self._audition = _button("Audition finalist", "auditionFinalist")
        self._audition.clicked.connect(self._presenter.audition_finalist)
        actions.addWidget(self._audition)
        self._choose = _button("Choose as keeper", "chooseKeeper")
        self._choose.clicked.connect(self._presenter.choose_keeper)
        actions.addWidget(self._choose)
        layout.addLayout(actions)
        self._keeper = _plain_label()
        self._keeper.setObjectName("savedKeeper")
        layout.addWidget(self._keeper)
        keeper_actions = QHBoxLayout()
        reopen = _button("Open saved selection", "openKeeperSelection")
        reopen.clicked.connect(self._presenter.show_keeper_selection)
        keeper_actions.addWidget(reopen)
        self._audition_keeper = _button("Audition keeper", "auditionKeeper")
        self._audition_keeper.clicked.connect(self._presenter.audition_keeper)
        keeper_actions.addWidget(self._audition_keeper)
        self._export = _button("Export keeper…", "exportKeeper")
        self._export.clicked.connect(self._export_keeper)
        keeper_actions.addWidget(self._export)
        layout.addLayout(keeper_actions)
        self._cleanup = _button("Clean up song passage…", "cleanUpSongPassage")
        layout.addWidget(self._cleanup, alignment=Qt.AlignmentFlag.AlignRight)
        return box

    def render(self, view: KeeperPaneVm) -> None:
        reference = view.audio_reference
        if reference != self._audio_reference:
            self._audio_reference = reference
            self._full_mix_heard.setChecked(False)
            self._joins_heard.setChecked(False)
            self._cite_blind.setChecked(False)
            self._eligible.setChecked(True)
            self._score.setValue(self._score.minimum())
            self._reason.clear()
        self.setEnabled(view.can_compare)
        self._joins_heard.setVisible(view.has_repair_joins)
        self._cite_blind.setVisible(view.can_cite_blind_review)
        self._record_review.setEnabled(view.can_review)
        self._render_saved_rubrics(view.rubrics)
        self._render_finalists(view)
        self._keeper.setText(view.keeper_label)
        self._audition_keeper.setEnabled(view.can_act_on_keeper)
        self._export.setEnabled(view.can_act_on_keeper)
        self._cleanup.setEnabled(view.can_act_on_keeper)

    def _render_saved_rubrics(self, options: tuple[Rubric, ...]) -> None:
        if options == self._rubrics:
            return
        self._rubrics = options
        with QSignalBlocker(self._saved_rubrics):
            self._saved_rubrics.clear()
            self._saved_rubrics.addItem("Use a saved rubric revision…")
            for rubric in options:
                self._saved_rubrics.addItem(
                    f"{rubric.name} · revision {rubric.revision}", rubric
                )

    def _render_finalists(self, view: KeeperPaneVm) -> None:
        self._finalist_rubric.setText(view.finalist_rubric)
        self._evidence.setText(view.finalist_evidence)
        with QSignalBlocker(self._finalists):
            if view.finalist_labels != self._finalist_labels:
                self._finalist_labels = view.finalist_labels
                self._finalists.clear()
                self._finalists.addItems(self._finalist_labels)
            if view.finalist_index is None:
                self._finalists.setCurrentItem(None)
            else:
                self._finalists.setCurrentRow(view.finalist_index)
        self._audition.setEnabled(view.can_act_on_finalist)
        self._choose.setEnabled(view.can_act_on_finalist)

    def _toggle_score(self, eligible: bool) -> None:
        self._score.setEnabled(eligible)

    def _use_saved_rubric(self) -> None:
        rubric = self._saved_rubrics.currentData()
        if isinstance(rubric, Rubric):
            self._rubric_name.setText(rubric.name)
            self._rubric_revision.setText(rubric.revision)
            self._criteria.setPlainText(rubric.criteria)

    def _save_review(self) -> None:
        eligible = self._eligible.isChecked()
        self._presenter.record_rubric_review(
            RubricJudgment(
                Rubric(
                    self._rubric_name.text().strip(),
                    self._rubric_revision.text().strip(),
                    self._criteria.toPlainText().strip(),
                ),
                eligible,
                self._score.value() if eligible else None,
                self._reason.toPlainText().strip(),
                self._full_mix_heard.isChecked(),
                self._joins_heard.isChecked(),
                self._cite_blind.isChecked(),
            )
        )

    def _compare_finalists(self) -> None:
        self._presenter.compare_finalists(
            self._rubric_name.text().strip(),
            self._rubric_revision.text().strip(),
            self._count.value(),
        )

    def _export_keeper(self) -> None:
        self._presenter.export_keeper(self._choose_keeper_destination)

    def _choose_keeper_destination(self) -> str:
        filename, _ = QFileDialog.getSaveFileName(
            self, "Export keeper WAV", "keeper.wav", "WAV files (*.wav)"
        )
        return filename


def _field(label: str, name: str) -> QLineEdit:
    field = QLineEdit()
    field.setObjectName(name)
    field.setAccessibleName(label)
    return field


def _editor(label: str, name: str) -> QPlainTextEdit:
    editor = QPlainTextEdit()
    editor.setObjectName(name)
    editor.setAccessibleName(label)
    editor.setMaximumHeight(editor.minimumSizeHint().height())
    return editor


def _button(text: str, name: str) -> QPushButton:
    button = QPushButton(text)
    button.setObjectName(name)
    return button


def _plain_label() -> QLabel:
    label = QLabel()
    label.setTextFormat(Qt.TextFormat.PlainText)
    label.setWordWrap(True)
    return label
