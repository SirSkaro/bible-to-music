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
from bible_music.domain.passage_plan import PassagePlan
from bible_music.domain.scripture import VerseReference
from bible_music.domain.scripture_parsing import GreedyScriptureParser

pytestmark = [pytest.mark.component, pytest.mark.q2]


class ExampleReferences:
    def resolve(self, reference: str) -> tuple[VerseReference, ...]:
        selected = {
            "Example 1:1–2": (1, 2),
            "Example 1:1–3": (1, 2, 3),
            "Example 1:4": (4,),
        }
        return tuple(
            VerseReference("Example", 1, verse) for verse in selected[reference]
        )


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
    scripture = ExampleReferences()
    parser = GreedyScriptureParser()
    window = PassagePlanner(
        PreviewPassage(scripture, parser),
        SavePassage(scripture, parser, store),
    )
    assert not window.findChild(QPushButton, "savePassage").isEnabled()
    window.findChild(QLineEdit, "scriptureTranslation").setText("Studio translation")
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
    window.findChild(QPlainTextEdit, "sourcePassageText").setPlainText(
        "1 Sing. Give thanks. 2 Listen, 3 everyone."
    )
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
    assert "Choose one of the available boundaries above." in status.toPlainText()
    assert cuts.item(0).text().startswith("Unavailable · After Sing.")
    assert cuts.item(0).checkState() is Qt.CheckState.Checked
    cuts.item(0).setCheckState(Qt.CheckState.Unchecked)
    cuts.item(1).setCheckState(Qt.CheckState.Checked)
    preview.click()
    assert status.toPlainText().splitlines()[:2] == ["Example 1:1", "Example 1:2–3"]
    assert "Example 1:1–3 · 3 verses" in status.toPlainText().splitlines()
    save.click()
    (saved,) = store.plans
    assert saved.pins == frozenset({3})
    assert saved.policy.require_verse_end


def test_producer_cannot_save_an_unresolved_source_endpoint(
    planner: tuple[PassagePlanner, PassageStore],
) -> None:
    window, store = planner
    reference = window.findChild(QLineEdit, "scriptureReference")
    text = window.findChild(QPlainTextEdit, "sourcePassageText")
    preview = window.findChild(QPushButton, "previewPassage")
    save = window.findChild(QPushButton, "savePassage")
    status = window.findChild(QPlainTextEdit, "passagePreviewStatus")
    assert not save.isEnabled()
    preview.click()
    assert status.toPlainText() == "Enter a Scripture range."
    assert not save.isEnabled()
    reference.setText("Example 2")
    preview.click()
    assert "was not found" in status.toPlainText()
    reference.setText("Example 1:1–2")
    text.setPlainText("1 Sing. Give thanks. Then clap. 2 Listen,")
    preview.click()
    assert status.toPlainText().startswith("Source endpoint conflicts")
    assert "Choose a different source endpoint above." in status.toPlainText()
    assert not save.isEnabled()
    reference.setText("Example 1:4")
    text.setPlainText("4 Hold")
    preview.click()
    assert "Revise the Scripture range" in status.toPlainText()
    assert "Example 1:4 · 1 verse" in status.toPlainText().splitlines()
    save.click()
    assert not store.plans


def test_clearing_a_partial_endpoint_keeps_the_producers_pinned_cut(
    planner: tuple[PassagePlanner, PassageStore],
) -> None:
    window, store = planner
    reference = window.findChild(QLineEdit, "scriptureReference")
    reference.setText("Example 1:1–2a")
    window.findChild(QPlainTextEdit, "sourcePassageText").setPlainText(
        "1 Sing. 2 Listen. Then stop."
    )
    preview = window.findChild(QPushButton, "previewPassage")
    save = window.findChild(QPushButton, "savePassage")
    endpoint = window.findChild(QComboBox, "sourceEndpoint")
    preview.click()
    endpoint.setCurrentIndex(1)
    cuts = window.findChild(QListWidget, "songBoundaries")
    cuts.item(0).setCheckState(Qt.CheckState.Checked)
    preview.click()

    endpoint.setCurrentIndex(0)
    assert not save.isEnabled()
    endpoint.setCurrentIndex(1)
    save.click()

    (saved,) = store.plans
    assert saved.pins == frozenset({1})


def test_a_new_planner_hides_the_endpoint_picker_until_preview(
    qt_app: QApplication,
) -> None:
    scripture = ExampleReferences()
    parser = GreedyScriptureParser()
    window = PassagePlanner(
        PreviewPassage(scripture, parser),
        SavePassage(scripture, parser, PassageStore()),
    )
    try:
        window.show()
        assert not window.findChild(QComboBox, "sourceEndpoint").isVisible()
    finally:
        window.close()
        window.deleteLater()


@pytest.mark.parametrize(
    ("first_verse", "listen_position", "then_position"),
    [("Sing.", 2, 3), ("word " * 259 + "Sing.", 261, 262)],
    ids=["short-source", "long-source"],
)
def test_the_endpoint_picker_shows_the_word_the_producer_chose(
    planner: tuple[PassagePlanner, PassageStore],
    first_verse: str,
    listen_position: int,
    then_position: int,
) -> None:
    window, _ = planner
    endpoint = window.findChild(QComboBox, "sourceEndpoint")
    window.findChild(QLineEdit, "scriptureReference").setText("Example 1:1–2a")
    window.findChild(QPlainTextEdit, "sourcePassageText").setPlainText(
        f"1 {first_verse} 2 Listen. Then stop."
    )
    window.findChild(QComboBox, "permittedEnding").setCurrentText("Any whole word")
    window.findChild(QPushButton, "previewPassage").click()
    cuts = window.findChild(QListWidget, "songBoundaries")

    assert endpoint.currentText() == "Choose a last word"
    assert not cuts.isEnabled()
    endpoint.setCurrentIndex(1)
    assert cuts.isEnabled()
    assert (
        endpoint.currentText()
        == f"After Listen. (Example 1:2) · before Then (Example 1:2) · word {listen_position}"
    )
    endpoint.setCurrentIndex(2)
    assert (
        endpoint.currentText()
        == f"After Then (Example 1:2) · before stop. (Example 1:2) · word {then_position}"
    )


def test_editing_the_paste_requires_choosing_a_new_partial_endpoint(
    planner: tuple[PassagePlanner, PassageStore],
) -> None:
    window, _ = planner
    window.findChild(QLineEdit, "scriptureReference").setText("Example 1:1–2a")
    text = window.findChild(QPlainTextEdit, "sourcePassageText")
    text.setPlainText("1 Sing. 2 Listen. Then stop.")
    preview = window.findChild(QPushButton, "previewPassage")
    preview.click()
    endpoint = window.findChild(QComboBox, "sourceEndpoint")
    endpoint.setCurrentIndex(1)
    save = window.findChild(QPushButton, "savePassage")
    assert save.isEnabled()

    text.setPlainText("1 Sing. 2 Wait. Then stop.")

    assert endpoint.isHidden()
    assert not save.isEnabled()
    preview.click()
    assert endpoint.currentText() == "Choose a last word"
    assert not save.isEnabled()


def test_producer_can_retry_saving_a_valid_plan_after_storage_recovers(
    planner: tuple[PassagePlanner, PassageStore],
) -> None:
    window, store = planner
    window.findChild(QLineEdit, "scriptureReference").setText("Example 1:1–2")
    window.findChild(QPlainTextEdit, "sourcePassageText").setPlainText(
        "1 Sing. Give thanks. 2 Listen,"
    )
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
    assert (saved.source.start, saved.source.stop) == (0, 4)
    window.reset()
    assert not save.isEnabled()
    assert not verse_end.isChecked()
    assert not window.findChild(QLineEdit, "scriptureReference").text()
    assert (
        window.findChild(QComboBox, "permittedEnding").currentText()
        == "Sentence endings"
    )
