from collections.abc import Callable
from pathlib import Path

from PySide6.QtCore import QBuffer, QCoreApplication, QEvent, Qt
from PySide6.QtMultimedia import QMediaPlayer
from PySide6.QtTest import QTest
from PySide6.QtWidgets import (
    QComboBox,
    QFileDialog,
    QLabel,
    QLineEdit,
    QListWidget,
    QPlainTextEdit,
    QPushButton,
    QScrollArea,
    QTreeWidget,
    QWidget,
)
from pytest import MonkeyPatch

from bible_music.main import desktop


class QtPassagesDriver:
    def __init__(
        self,
        database: Path,
        wait_until: Callable[[Callable[[], bool]], bool],
        monkeypatch: MonkeyPatch,
    ) -> None:
        self._database = database
        self._wait_until = wait_until
        self._monkeypatch = monkeypatch
        self._window: QWidget | None = None

    def open_workspace(self) -> None:
        self._window = desktop.create_workspace_window(self._database)
        self._window.show()

    def close(self) -> None:
        window = self._window
        if window is not None:
            window.close()
            assert self._wait_until(lambda: not window.isVisible())
            self._window = None
            window.deleteLater()
            QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)

    def restart(self) -> None:
        self.close()
        self.open_workspace()

    def _button(self, name: str) -> QPushButton:
        assert self._window is not None
        button = self._window.findChild(QPushButton, name)
        assert button is not None and button.isVisible(), name
        return button

    def expect_passages_home(self) -> None:
        assert self._window is not None
        heading = self._window.findChild(QLabel, "passagesHeading")
        assert heading is not None and heading.isVisible()
        assert heading.text() == "Passages"
        assert self._button("newPassage").isEnabled()

    def open_existing_takes(self) -> None:
        self._click("existingTakes")

    def _click(self, name: str) -> None:
        button = self._button(name)
        assert button.isEnabled(), name
        assert self._window is not None
        pane = self._window.findChild(QScrollArea, "keeperControls")
        if pane is not None and pane.isAncestorOf(button):
            pane.ensureWidgetVisible(button)
        QTest.mouseClick(button, Qt.MouseButton.LeftButton)

    def _list(self, name: str) -> QListWidget:
        assert self._window is not None
        rows = self._window.findChild(QListWidget, name)
        assert rows is not None and rows.isVisible(), name
        return rows

    def expect_saved_passage(self, reference: str, progress: str) -> None:
        rows = self._list("sourcePassages")
        assert any(
            reference in rows.item(index).text() and progress in rows.item(index).text()
            for index in range(rows.count())
        )

    def open_source_passage(self, reference: str) -> None:
        rows = self._list("sourcePassages")
        (row,) = [
            rows.item(index)
            for index in range(rows.count())
            if rows.item(index).text().startswith(reference)
        ]
        rows.setCurrentItem(row)
        self._click("openSourcePassage")

    def open_song_passage(self, number: int) -> None:
        self._list("songPassages").setCurrentRow(number - 1)
        self._click("openSongPassage")

    def audition_keeper(self, take: str, revision: str, score: int, wav: bytes) -> None:
        assert self._window is not None
        browser = self._window.findChild(QTreeWidget, "takeBrowser")
        first_group = browser.topLevelItem(0)
        browser.setCurrentItem(first_group.child(0))
        self._click("openBrowsedTake")
        keeper_selection = self._window.findChild(QPushButton, "showKeeperSelection")
        assert self._wait_until(
            lambda: keeper_selection.isVisible() and keeper_selection.isEnabled()
        )
        self._click("showKeeperSelection")
        keeper = self._window.findChild(QLabel, "savedKeeper")
        assert self._wait_until(
            lambda: keeper.text() == f"Keeper · {take} · {revision} · {score}/100"
        )
        self._click("auditionKeeper")
        status = self._window.findChild(QLabel, "reviewStatus")
        assert self._wait_until(lambda: status.text() == "Playing keeper.")
        media = self._window.findChild(QMediaPlayer)
        recording = media.sourceDevice()
        assert isinstance(recording, QBuffer) and bytes(recording.data()) == wav

    def export_keeper(self, destination: Path) -> None:
        def selected_file(*args: object) -> tuple[str, str]:
            return str(destination), ""

        with self._monkeypatch.context() as chooser:
            chooser.setattr(QFileDialog, "getSaveFileName", selected_file)
            self._click("exportKeeper")
            assert self._wait_until(destination.is_file)

    def start_passage(self, edition: str, reference: str) -> None:
        self._click("newPassage")
        assert self._window is not None
        editions = self._window.findChild(QComboBox, "scriptureEdition")
        assert editions.findText(edition) >= 0, edition
        editions.setCurrentText(edition)
        field = self._window.findChild(QLineEdit, "scriptureReference")
        field.setText(reference)
        self._click("previewPassage")

    def expect_passage_error(self, text: str) -> None:
        assert self._window is not None
        status = self._window.findChild(QPlainTextEdit, "passagePreviewStatus")
        assert text in status.toPlainText(), status.toPlainText()
        assert not self._button("savePassage").isEnabled()

    def allow_any_word(self) -> None:
        assert self._window is not None
        endings = self._window.findChild(QComboBox, "permittedEnding")
        endings.setCurrentText("Any whole word")
        self._click("previewPassage")

    def save_passage(self) -> None:
        self._click("savePassage")

    def expect_takes(self, *take_names: str) -> None:
        assert self._window is not None
        browser = self._window.findChild(QTreeWidget, "takeBrowser")
        assert browser is not None and browser.isVisible()
        assert self._wait_until(lambda: browser.topLevelItemCount() > 0)
        groups = [
            browser.topLevelItem(index) for index in range(browser.topLevelItemCount())
        ]
        shown = [
            group.child(index).text(0)
            for group in groups
            for index in range(group.childCount())
        ]
        assert sorted(shown) == sorted(take_names)
