from collections.abc import Iterator

import pytest
from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QApplication,
    QCheckBox,
    QComboBox,
    QLineEdit,
    QListWidget,
    QPlainTextEdit,
    QPushButton,
)

from bible_music.app.passage_planning.errors import PassageStorageError
from bible_music.app.passage_planning.preview_passage import PreviewPassage
from bible_music.app.passage_planning.save_passage import SavePassage
from bible_music.desktop_adapter.passage_planner import PassagePlanner
from bible_music.domain.passage_plan import (
    BibleEdition,
    PassagePlan,
    ScriptureWord,
    WordEnding,
)
from bible_music.domain.scripture import ScriptureRange

pytestmark = [pytest.mark.component, pytest.mark.q2]


class ExampleEdition:
    def resolve(
        self, edition_id: str, reference: str
    ) -> tuple[BibleEdition, ScriptureRange]:
        edition = BibleEdition(
            "example",
            (
                ScriptureWord("Sing.", "Example 1:1", WordEnding.SENTENCE),
                ScriptureWord("Give", "Example 1:1"),
                ScriptureWord("thanks.", "Example 1:1", WordEnding.SENTENCE, True),
                ScriptureWord("Listen,", "Example 1:2", WordEnding.OTHER, True),
                ScriptureWord("everyone.", "Example 1:3", WordEnding.SENTENCE, True),
                ScriptureWord("Hold", "Example 1:4", WordEnding.OTHER, True),
            ),
        )
        stop = {"Example 1:1": 3, "Example 1:1–2": 4, "Example 1:1–3": 5}
        if edition_id != edition.id:
            raise KeyError(edition_id)
        if reference == "Example 1:4":
            return edition, ScriptureRange(edition_id, 5, 6)
        return edition, ScriptureRange(edition_id, 0, stop[reference])


class PassageStore:
    def __init__(self) -> None:
        self.plans: list[PassagePlan] = []
        self.unavailable = False

    def save(self, plan: PassagePlan) -> None:
        if self.unavailable:
            raise PassageStorageError("Could not save the passage plan.")
        self.plans.append(plan)


@pytest.fixture
def planner(qt_app: QApplication) -> Iterator[tuple[PassagePlanner, PassageStore]]:
    store = PassageStore()
    edition = ExampleEdition()
    window = PassagePlanner(
        PreviewPassage(edition),
        SavePassage(edition, store),
        {"example": "Example edition"},
        lambda passage: f"Range {passage.start} through {passage.stop}",
    )
    try:
        yield window, store
    finally:
        window.close()
        window.deleteLater()


def test_producer_keeps_a_conflicting_pin_until_changing_it(
    planner: tuple[PassagePlanner, PassageStore],
) -> None:
    window, store = planner
    window.findChild(QLineEdit, "scriptureReference").setText("Example 1:1–3")
    preview = window.findChild(QPushButton, "previewPassage")
    save = window.findChild(QPushButton, "savePassage")
    cuts = window.findChild(QListWidget, "songBoundaries")
    status = window.findChild(QPlainTextEdit, "passagePreviewStatus")
    assert status.isReadOnly()
    assert cuts.wordWrap()
    preview.click()
    assert [cuts.item(row).text() for row in range(cuts.count())] == [
        "After Sing. (Example 1:1) · before Give (Example 1:1) · word 1",
        "After thanks. (Example 1:1) · before Listen, (Example 1:2) · word 3",
    ]
    cuts.item(0).setCheckState(Qt.CheckState.Checked)
    assert not save.isEnabled()
    window.findChild(QCheckBox).setChecked(True)
    preview.click()
    assert not save.isEnabled()
    assert status.toPlainText().startswith("Pinned cut conflicts")
    assert cuts.item(0).text().startswith("Unavailable · After Sing.")
    assert cuts.item(0).checkState() is Qt.CheckState.Checked
    cuts.item(0).setCheckState(Qt.CheckState.Unchecked)
    cuts.item(1).setCheckState(Qt.CheckState.Checked)
    preview.click()
    assert status.toPlainText() == "Range 0 through 3\nRange 3 through 5"
    save.click()
    (saved,) = store.plans
    assert saved.pins == frozenset({3})
    assert saved.policy.require_verse_end


def test_producer_cannot_save_an_unresolved_source_endpoint(
    planner: tuple[PassagePlanner, PassageStore],
) -> None:
    window, store = planner
    reference = window.findChild(QLineEdit, "scriptureReference")
    preview = window.findChild(QPushButton, "previewPassage")
    save = window.findChild(QPushButton, "savePassage")
    status = window.findChild(QPlainTextEdit, "passagePreviewStatus")
    assert not save.isEnabled()
    preview.click()
    assert status.toPlainText() == "Enter a Scripture range."
    reference.setText("Example 2")
    preview.click()
    assert "was not found" in status.toPlainText()
    reference.setText("Example 1:1–2")
    preview.click()
    assert status.toPlainText().startswith("Source endpoint conflicts")
    assert "Try ending the source after everyone." in status.toPlainText()
    assert not save.isEnabled()
    reference.setText("Example 1:4")
    preview.click()
    assert "No legal alternatives" in status.toPlainText()
    save.click()
    assert not store.plans


def test_producer_can_retry_saving_a_valid_plan_after_storage_recovers(
    planner: tuple[PassagePlanner, PassageStore],
) -> None:
    window, store = planner
    window.findChild(QLineEdit, "scriptureReference").setText("Example 1:1–2")
    window.findChild(QComboBox, "permittedEnding").setCurrentText("Any whole word")
    verse_end = window.findChild(QCheckBox)
    verse_end.setChecked(True)
    window.findChild(QPushButton, "previewPassage").click()
    save = window.findChild(QPushButton, "savePassage")
    store.unavailable = True
    save.click()
    assert (
        window.findChild(QPlainTextEdit, "passagePreviewStatus").toPlainText()
        == "Could not save the passage plan."
    )
    assert not store.plans
    store.unavailable = False
    save.click()
    (saved,) = store.plans
    assert saved.source == ScriptureRange("example", 0, 4)
    window.reset()
    assert not save.isEnabled()
    assert not verse_end.isChecked()
    assert not window.findChild(QLineEdit, "scriptureReference").text()
    assert (
        window.findChild(QComboBox, "permittedEnding").currentText()
        == "Sentence endings"
    )
