from collections.abc import Callable, Iterator
from unittest.mock import Mock

import pytest
from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QApplication,
    QCheckBox,
    QComboBox,
    QLabel,
    QLineEdit,
    QListWidget,
    QPlainTextEdit,
    QPushButton,
    QSplitter,
)

from bible_music.app.passage_planning.errors import PassageStorageError
from bible_music.app.passage_planning.preview_passage import PreviewPassage
from bible_music.app.passage_planning.save_passage import SavePassage
from bible_music.desktop_adapter.passage_gateway import QtPassageGateway
from bible_music.desktop_adapter.passage_planner import PassagePlanner
from bible_music.desktop_adapter.passage_presenter import (
    Boundary,
    PassageGateway,
    PassagePresenter,
    PassagePreview,
)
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


def _window(store: PassageStore) -> PassagePlanner:
    scripture = ExampleReferences()
    parser = GreedyScriptureParser()
    gateway = QtPassageGateway(
        PreviewPassage(scripture, parser),
        Mock(),
        SavePassage(scripture, parser, store),
    )
    window = PassagePlanner(PassagePresenter(gateway))
    gateway.setParent(window)
    return window


@pytest.fixture
def planner(qt_app: QApplication) -> Iterator[tuple[PassagePlanner, PassageStore]]:
    store = PassageStore()
    window = _window(store)
    assert not window.findChild(QPushButton, "savePassage").isEnabled()
    window.findChild(QLineEdit, "scriptureTranslation").setText("Studio translation")
    try:
        yield window, store
    finally:
        window.close()
        window.deleteLater()


def test_producer_keeps_a_conflicting_pin_until_changing_it(
    planner: tuple[PassagePlanner, PassageStore],
    qt_wait: Callable[[Callable[[], bool]], bool],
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
    assert qt_wait(window.isEnabled)
    assert [cuts.item(row).text() for row in range(cuts.count())] == [
        "After Sing. (Example 1:1) · before Give (Example 1:1) · word 1",
        "After thanks. (Example 1:1) · before Listen, (Example 1:2) · word 3",
    ]
    cuts.item(0).setCheckState(Qt.CheckState.Checked)
    assert not save.isEnabled()
    window.findChild(QCheckBox).setChecked(True)
    preview.click()
    assert qt_wait(window.isEnabled)
    assert not save.isEnabled()
    assert status.toPlainText().startswith("Pinned cut conflicts")
    assert "Choose one of the available boundaries in the list." in status.toPlainText()
    assert cuts.item(0).text().startswith("Unavailable · After Sing.")
    assert cuts.item(0).checkState() is Qt.CheckState.Checked
    cuts.item(0).setCheckState(Qt.CheckState.Unchecked)
    cuts.item(1).setCheckState(Qt.CheckState.Checked)
    preview.click()
    assert qt_wait(window.isEnabled)
    assert (
        "Song 1 · Example 1:1 · Producer pinned\nSing. Give thanks."
        in status.toPlainText()
    )
    assert (
        "Song 2 · Example 1:2–3 · Source endpoint\nListen, everyone."
        in status.toPlainText()
    )
    assert "Example 1:1–3 · 3 verses" in status.toPlainText().splitlines()
    save.click()
    assert qt_wait(window.isEnabled)
    (saved,) = store.plans
    assert saved.pins == frozenset({3})
    assert saved.policy.require_verse_end


def test_producer_cannot_save_an_unresolved_source_endpoint(
    planner: tuple[PassagePlanner, PassageStore],
    qt_wait: Callable[[Callable[[], bool]], bool],
) -> None:
    window, store = planner
    reference = window.findChild(QLineEdit, "scriptureReference")
    text = window.findChild(QPlainTextEdit, "sourcePassageText")
    preview = window.findChild(QPushButton, "previewPassage")
    save = window.findChild(QPushButton, "savePassage")
    status = window.findChild(QPlainTextEdit, "passagePreviewStatus")
    assert not save.isEnabled()
    preview.click()
    assert qt_wait(window.isEnabled)
    assert status.toPlainText() == "Enter a Scripture range."
    assert not save.isEnabled()
    reference.setText("Example 2")
    preview.click()
    assert qt_wait(window.isEnabled)
    assert "was not found" in status.toPlainText()
    reference.setText("Example 1:1–2")
    text.setPlainText("1 Sing. Give thanks. Then clap. 2 Listen,")
    preview.click()
    assert qt_wait(window.isEnabled)
    assert status.toPlainText().startswith("Source endpoint conflicts")
    assert "Choose a different source endpoint above." in status.toPlainText()
    assert not save.isEnabled()
    reference.setText("Example 1:4")
    text.setPlainText("4 Hold")
    preview.click()
    assert qt_wait(window.isEnabled)
    assert "Revise the Scripture range" in status.toPlainText()
    assert "Example 1:4 · 1 verse" in status.toPlainText().splitlines()
    save.click()
    assert qt_wait(window.isEnabled)
    assert not store.plans


def test_clearing_a_partial_endpoint_keeps_the_producers_pinned_cut(
    planner: tuple[PassagePlanner, PassageStore],
    qt_wait: Callable[[Callable[[], bool]], bool],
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
    assert qt_wait(window.isEnabled)
    endpoint.setCurrentIndex(1)
    assert qt_wait(window.isEnabled)
    cuts = window.findChild(QListWidget, "songBoundaries")
    cuts.item(0).setCheckState(Qt.CheckState.Checked)
    preview.click()
    assert qt_wait(window.isEnabled)

    endpoint.setCurrentIndex(0)
    assert qt_wait(window.isEnabled)
    assert not save.isEnabled()
    endpoint.setCurrentIndex(1)
    assert qt_wait(window.isEnabled)
    save.click()
    assert qt_wait(window.isEnabled)

    (saved,) = store.plans
    assert saved.pins == frozenset({1})


def test_a_new_planner_hides_the_endpoint_picker_until_preview(
    qt_app: QApplication,
) -> None:
    window = _window(PassageStore())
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
    qt_wait: Callable[[Callable[[], bool]], bool],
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
    assert qt_wait(window.isEnabled)
    cuts = window.findChild(QListWidget, "songBoundaries")

    assert endpoint.currentText() == "Choose a last word"
    assert not cuts.isEnabled()
    endpoint.setCurrentIndex(1)
    assert qt_wait(window.isEnabled)
    assert cuts.isEnabled()
    assert (
        endpoint.currentText()
        == f"After Listen. (Example 1:2) · before Then (Example 1:2) · word {listen_position}"
    )
    endpoint.setCurrentIndex(2)
    assert qt_wait(window.isEnabled)
    assert (
        endpoint.currentText()
        == f"After Then (Example 1:2) · before stop. (Example 1:2) · word {then_position}"
    )


def test_editing_the_paste_requires_choosing_a_new_partial_endpoint(
    planner: tuple[PassagePlanner, PassageStore],
    qt_wait: Callable[[Callable[[], bool]], bool],
) -> None:
    window, _ = planner
    window.findChild(QLineEdit, "scriptureReference").setText("Example 1:1–2a")
    text = window.findChild(QPlainTextEdit, "sourcePassageText")
    text.setPlainText("1 Sing. 2 Listen. Then stop.")
    preview = window.findChild(QPushButton, "previewPassage")
    preview.click()
    assert qt_wait(window.isEnabled)
    endpoint = window.findChild(QComboBox, "sourceEndpoint")
    endpoint.setCurrentIndex(1)
    assert qt_wait(window.isEnabled)
    save = window.findChild(QPushButton, "savePassage")
    assert save.isEnabled()

    text.setPlainText("1 Sing. 2 Wait. Then stop.")

    assert endpoint.isHidden()
    assert not save.isEnabled()
    preview.click()
    assert qt_wait(window.isEnabled)
    assert endpoint.currentText() == "Choose a last word"
    assert not save.isEnabled()


def test_producer_can_retry_saving_a_valid_plan_after_storage_recovers(
    planner: tuple[PassagePlanner, PassageStore],
    qt_wait: Callable[[Callable[[], bool]], bool],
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
    assert qt_wait(window.isEnabled)
    save = window.findChild(QPushButton, "savePassage")
    store.unavailable = True
    save.click()
    assert qt_wait(window.isEnabled)
    assert (
        window.findChild(QPlainTextEdit, "passagePreviewStatus").toPlainText()
        == "Could not save the passage plan."
    )
    assert not store.plans
    store.unavailable = False
    save.click()
    assert qt_wait(window.isEnabled)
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


@pytest.fixture
def editable_plan(qt_app: QApplication) -> Iterator[tuple[PassagePlanner, Mock]]:
    gateway = Mock(spec_set=PassageGateway)
    window = PassagePlanner(PassagePresenter(gateway))
    try:
        window.show()
        window.findChild(QLineEdit, "scriptureTranslation").setText("Studio")
        yield window, gateway
    finally:
        window.close()
        window.deleteLater()


def test_planner_keeps_both_panes_readable_when_resizing(
    editable_plan: tuple[PassagePlanner, Mock],
) -> None:
    window, _ = editable_plan
    panels = window.findChild(QSplitter)
    assert all(label.wordWrap() for label in panels.findChildren(QLabel))
    panels.setSizes([0, panels.width()])
    assert window.findChild(QListWidget, "songBoundaries").width() > 0
    panels.setSizes([panels.width(), 0])
    assert window.findChild(QPlainTextEdit, "passagePreviewStatus").width() > 0


def test_producer_revises_suggestions_and_saves_only_the_inspected_partition(
    editable_plan: tuple[PassagePlanner, Mock],
) -> None:
    window, gateway = editable_plan
    window.findChild(QLineEdit, "scriptureReference").setText("Example 1:1")
    text = window.findChild(QPlainTextEdit, "sourcePassageText")
    text.setPlainText("1 Sing. Wait. Listen. Remember.")
    cuts = window.findChild(QListWidget, "songBoundaries")
    save = window.findChild(QPushButton, "savePassage")
    remove = window.findChild(QPushButton, "removeSongBoundary")
    ask = window.findChild(QPushButton, "proposeSongBoundaries")
    ask.click()
    assert not text.isEnabled() and not save.isEnabled()
    boundaries = (
        Boundary(1, "Sing."),
        Boundary(2, "Wait."),
        Boundary(3, "Listen."),
    )
    answer = PassagePreview("Three songs.", boundaries, frozenset({1, 3}), valid=True)
    gateway.propose.call_args.args[1](answer)
    assert text.isEnabled() and save.isEnabled()
    assert not remove.isEnabled()
    cuts.setCurrentRow(1)
    assert not remove.isEnabled()
    cuts.setCurrentRow(0)
    assert remove.isEnabled()
    assert cuts.currentItem().text() == "Sing. · Artist proposed"
    remove.click()
    assert not save.isEnabled() and not remove.isEnabled()
    assert cuts.currentItem().text() == "Sing."
    cuts.setCurrentRow(2)
    cuts.currentItem().setCheckState(Qt.CheckState.Checked)
    assert cuts.currentItem().text() == "Listen. · Producer pinned"
    assert remove.isEnabled()
    ask.click()
    new_request, _, fail = gateway.propose.call_args.args
    assert new_request.pins == {3} and not new_request.cuts
    fail("Cannot propose cuts.")
    status = window.findChild(QPlainTextEdit, "passagePreviewStatus")
    assert status.toPlainText() == "Cannot propose cuts."
    assert not save.isEnabled()
    ask.click()
    gateway.propose.call_args.args[1](
        PassagePreview("Revised.", boundaries, frozenset({2}), valid=True)
    )
    assert cuts.item(2).checkState() == Qt.CheckState.Checked
    assert cuts.item(1).text() == "Wait. · Artist proposed"
    assert save.isEnabled()
    save.click()
    choices, _, _ = gateway.save.call_args.args
    assert choices.pins == {3} and choices.cuts == {2}
    gateway.save.call_args.args[1](Mock())


def test_a_changed_set_of_positions_never_selects_an_unrelated_cut(
    editable_plan: tuple[PassagePlanner, Mock],
) -> None:
    window, gateway = editable_plan
    window.findChild(QLineEdit, "scriptureReference").setText("Example 1:1–2")
    window.findChild(QPlainTextEdit, "sourcePassageText").setPlainText(
        "1 We sing; 2 listen. Again."
    )
    ask = window.findChild(QPushButton, "proposeSongBoundaries")
    cuts = window.findChild(QListWidget, "songBoundaries")
    remove = window.findChild(QPushButton, "removeSongBoundary")
    ask.click()
    gateway.propose.call_args.args[1](
        PassagePreview(
            "Two songs.", (Boundary(3, "After listen."),), frozenset({3}), valid=True
        )
    )
    cuts.setCurrentRow(0)
    assert remove.isEnabled()

    window.findChild(QComboBox, "permittedEnding").setCurrentText(
        "Sentence endings or semicolons"
    )
    window.findChild(QCheckBox).setChecked(True)
    ask.click()
    gateway.propose.call_args.args[1](
        PassagePreview(
            "Two songs.", (Boundary(2, "After sing;"),), frozenset({2}), valid=True
        )
    )
    assert cuts.currentItem() is None
    assert not remove.isEnabled()
