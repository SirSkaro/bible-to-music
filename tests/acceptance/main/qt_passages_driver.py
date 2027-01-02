from collections.abc import Callable, Iterator
from contextlib import contextmanager
from pathlib import Path
from sqlite3 import Connection
from threading import Event

from PySide6.QtCore import QBuffer, QCoreApplication, QEvent, Qt, QTimer
from PySide6.QtMultimedia import QMediaPlayer
from PySide6.QtTest import QTest
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QFileDialog,
    QGroupBox,
    QInputDialog,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMessageBox,
    QPlainTextEdit,
    QPushButton,
    QScrollArea,
    QSpinBox,
    QTabWidget,
    QTreeWidget,
    QWidget,
)
from pytest import MonkeyPatch

from bible_music.app.generation.errors import RecoveryFailed
from bible_music.domain.generation_progress import GenerationProgress, GenerationReport
from bible_music.domain.generation_request import (
    GeneratedPerformance,
    GenerationRequest,
)
from bible_music.domain.production_run import Evidence, Status
from bible_music.domain.take_review import ObservedWord, TimingPrecision, WordTiming
from bible_music.domain.usd import ZERO_USD
from bible_music.main import desktop

from .conftest import RecordedListener


class QtPassagesDriver:
    def __init__(
        self,
        database: Path,
        wait_until: Callable[[Callable[[], bool]], bool],
        monkeypatch: MonkeyPatch,
        create_window: Callable[
            [Path, RecordedListener | None], QWidget
        ] = desktop.create_workspace_window,
    ) -> None:
        self._database = database
        self._wait_until = wait_until
        self._monkeypatch = monkeypatch
        self._window: QWidget | None = None
        self._listener: RecordedListener | None = None
        self._release = Event()
        self._release.set()
        self._started = Event()
        self._create_window = create_window

    def open_workspace(self) -> None:
        self._window = self._create_window(self._database, self._listener)
        self._window.show()

    def close(self) -> None:
        if self._window is not None:
            self._window.close()
            self.wait_for_close()

    def request_close_while_busy(self) -> None:
        assert self._window is not None
        assert not self._window.close()
        assert self._window.isVisible()

    def wait_for_close(self) -> None:
        window = self._window
        assert window is not None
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

    def set_recording_limit(self, limit_bytes: int) -> None:
        def entered_limit(*args: object, **kwargs: object) -> tuple[str, bool]:
            return str(limit_bytes), True

        with self._monkeypatch.context() as dialog:
            dialog.setattr(QInputDialog, "getText", entered_limit)
            self._click("setRecordingLimit")

    def expect_recording_usage(
        self, used_bytes: int, limit_bytes: int, overage_bytes: int = 0
    ) -> None:
        assert self._window is not None
        usage = self._window.findChild(QLabel, "workspaceRecordingUsage")
        assert usage is not None and usage.isVisible()
        assert self._wait_until(lambda: f"{used_bytes:,} bytes used" in usage.text())
        assert f"{limit_bytes:,} byte limit" in usage.text()
        if overage_bytes:
            assert f"{overage_bytes:,} bytes over" in usage.text()

    def open_registered_take(self, take_id: str) -> None:
        assert self._window is not None
        browser = self._window.findChild(QTreeWidget, "takeBrowser")
        assert self._wait_until(
            lambda: bool(
                browser.findItems(
                    take_id, Qt.MatchFlag.MatchExactly | Qt.MatchFlag.MatchRecursive
                )
            )
        )
        (take,) = browser.findItems(
            take_id, Qt.MatchFlag.MatchExactly | Qt.MatchFlag.MatchRecursive
        )
        browser.setCurrentItem(take)
        self._click("openBrowsedTake")
        self._expect_review_status("Take opened.")

    def audition_open_take(self, wav: bytes) -> None:
        self._click("playTake")
        self._expect_review_status("Playing take.")
        assert self._window is not None
        recording = self._window.findChild(QMediaPlayer).sourceDevice()
        assert isinstance(recording, QBuffer) and bytes(recording.data()) == wav

    def delete_open_take(self, *, confirm: bool) -> str:
        preview = self._confirm_deletion("deleteTake", confirm)
        self._expect_review_status("Take deleted." if confirm else "Deletion canceled.")
        return preview

    def _confirm_deletion(
        self,
        action: str,
        confirm: bool,
        before_confirmation: Callable[[], object] | None = None,
    ) -> str:
        previews: list[str] = []

        def choose(box: QMessageBox) -> int:
            previews.append(
                "\n".join((box.text(), box.informativeText(), box.detailedText()))
            )
            if before_confirmation:
                before_confirmation()
            button = (
                QMessageBox.StandardButton.Yes
                if confirm
                else QMessageBox.StandardButton.Cancel
            )
            box.button(button).click()
            return box.result()

        with self._monkeypatch.context() as dialog:
            dialog.setattr(QMessageBox, "exec", choose)
            self._click(action)
            assert self._wait_until(lambda: bool(previews))
        (preview,) = previews
        return preview

    def _expect_review_status(self, message: str) -> None:
        assert self._window is not None
        status = self._window.findChild(QLabel, "reviewStatus")
        assert self._wait_until(lambda: message in status.text()), status.text()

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

    def expect_no_saved_passage(self, reference: str) -> None:
        rows = self._list("sourcePassages")
        assert all(
            not rows.item(index).text().startswith(reference)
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

    @contextmanager
    def another_session(self) -> Iterator["QtPassagesDriver"]:
        editor = QtPassagesDriver(
            self._database, self._wait_until, self._monkeypatch, self._create_window
        )
        editor.open_workspace()
        try:
            yield editor
        finally:
            editor.close()

    def delete_source_passage(
        self, before_confirmation: Callable[[], object] | None = None
    ) -> str:
        return self._confirm_deletion("deletePassagePlan", True, before_confirmation)

    def expect_deletion_preview_blocked(self, reason: str) -> None:
        shown: list[QMessageBox] = []

        def cancel(box: QMessageBox) -> int:
            shown.append(box)
            return int(QMessageBox.StandardButton.Cancel)

        with self._monkeypatch.context() as dialog:
            dialog.setattr(QMessageBox, "exec", cancel)
            self._click("deletePassagePlan")
        assert not shown
        self.expect_deletion_blocked(reason)

    def expect_deletion_blocked(self, reason: str) -> None:
        assert self._window is not None
        status = self._window.findChild(QLabel, "passagesStatus")
        assert status.isVisible() and reason in status.text(), status.text()
        assert self._button("deletePassagePlan").isEnabled()

    def open_song_passage(self, number: int) -> None:
        self._list("songPassages").setCurrentRow(number - 1)
        self._click("openSongPassage")

    def clean_up_song_passage(self, retention: str, *, confirm: bool) -> str:
        def choose_retention(
            parent: QWidget,
            title: str,
            label: str,
            choices: list[str],
            **options: object,
        ) -> tuple[str, bool]:
            assert retention in choices
            return retention, True

        with self._monkeypatch.context() as dialog:
            dialog.setattr(QInputDialog, "getItem", choose_retention)
            preview = self._confirm_deletion("cleanUpSongPassage", confirm)
        self._expect_review_status(
            "Song passage cleaned up." if confirm else "Cleanup canceled."
        )
        return preview

    def audition_keeper(self, take: str, revision: str, score: int, wav: bytes) -> None:
        assert self._window is not None
        browser = self._window.findChild(QTreeWidget, "takeBrowser")
        first_group = browser.topLevelItem(0)
        browser.setCurrentItem(first_group.child(0))
        self._click("openBrowsedTake")
        self.open_keeper_selection()
        keeper = self._window.findChild(QLabel, "savedKeeper")
        assert self._wait_until(
            lambda: keeper.text() == f"Keeper · {take} · {revision} · {score}/100"
        )
        self._click("auditionKeeper")
        self._expect_audition("Playing keeper.", wav)

    def open_keeper_selection(self) -> None:
        assert self._window is not None
        keeper_selection = self._window.findChild(QPushButton, "showKeeperSelection")
        assert self._wait_until(
            lambda: keeper_selection.isVisible() and keeper_selection.isEnabled()
        )
        self._click("showKeeperSelection")
        self._expect_review_status("Keeper selection opened.")

    def audition_finalist(self, position: int, wav: bytes) -> None:
        self._list("finalistList").setCurrentRow(position - 1)
        self._click("auditionFinalist")
        self._expect_audition("Playing finalist.", wav)

    def _expect_audition(self, message: str, wav: bytes) -> None:
        self._expect_review_status(message)
        assert self._window is not None
        media = self._window.findChild(QMediaPlayer)
        recording = media.sourceDevice()
        assert isinstance(recording, QBuffer) and bytes(recording.data()) == wav

    def choose_finalist_as_keeper(self) -> None:
        self._click("chooseKeeper")
        self._expect_review_status("Keeper saved.")

    def export_keeper(self, destination: Path) -> None:
        def selected_file(*args: object) -> tuple[str, str]:
            return str(destination), ""

        with self._monkeypatch.context() as chooser:
            chooser.setattr(QFileDialog, "getSaveFileName", selected_file)
            self._click("exportKeeper")
            assert self._wait_until(destination.is_file)

    def start_passage(self, translation: str, reference: str, text: str) -> None:
        self._click("newPassage")
        assert self._window is not None
        label = self._window.findChild(QLineEdit, "scriptureTranslation")
        assert label is not None and label.isVisible()
        label.setText(translation)
        field = self._window.findChild(QLineEdit, "scriptureReference")
        field.setText(reference)
        self.paste_source_passage(text)

    def paste_source_passage(self, text: str) -> None:
        assert self._window is not None
        editor = self._window.findChild(QPlainTextEdit, "sourcePassageText")
        assert editor is not None and editor.isVisible()
        editor.setPlainText(text)

    def preview_passage(self) -> None:
        self._click("previewPassage")
        self._wait_for_planner()

    def ask_artist_to_propose_cuts(self) -> None:
        self._click("proposeSongBoundaries")
        self._wait_for_planner()

    def _wait_for_planner(self) -> None:
        assert self._wait_until(self._button("previewPassage").isEnabled)

    def expect_planned_song(
        self, number: int, reference: str, ending: str, text: str
    ) -> None:
        self.expect_passage_preview(f"Song {number} · {reference} · {ending}\n{text}\n")

    def expect_verse_only(self, text: str) -> None:
        assert self._window is not None
        preview = self._window.findChild(QPlainTextEdit, "arrangementPreview")
        assert preview is not None and preview.isVisible()
        assert "Structure · Verse only" in preview.toPlainText()
        assert preview.toPlainText().endswith(f"\n{text}")

    def expect_passage_error(self, text: str) -> None:
        self.expect_passage_preview(text)
        assert not self._button("savePassage").isEnabled()

    def expect_passage_preview(self, text: str) -> None:
        assert self._window is not None
        status = self._window.findChild(QPlainTextEdit, "passagePreviewStatus")
        assert text in status.toPlainText(), status.toPlainText()

    def end_source_after(self, word: str) -> None:
        assert self._window is not None
        endings = self._window.findChild(QComboBox, "sourceEndpoint")
        assert endings is not None and endings.isVisible()
        (choice,) = [
            index
            for index in range(endings.count())
            if endings.itemText(index).startswith(f"After {word} (")
        ]
        endings.setCurrentIndex(choice)
        self._wait_for_planner()

    def allow_any_word(self) -> None:
        self._permit_endings("Any whole word")

    def allow_semicolons(self) -> None:
        self._permit_endings("Sentence endings or semicolons")

    def _permit_endings(self, choice: str) -> None:
        assert self._window is not None
        endings = self._window.findChild(QComboBox, "permittedEnding")
        endings.setCurrentText(choice)

    def pin_cut_after(self, word: str) -> None:
        self._boundary_after(word).setCheckState(Qt.CheckState.Checked)

    def remove_cut_after(self, word: str) -> None:
        self._list("songBoundaries").setCurrentItem(self._boundary_after(word))
        self._click("removeSongBoundary")

    def _boundary_after(self, word: str) -> QListWidgetItem:
        rows = self._list("songBoundaries")
        (boundary,) = [
            rows.item(index)
            for index in range(rows.count())
            if rows.item(index).text().startswith(f"After {word} (")
        ]
        return boundary

    def save_passage(self) -> None:
        self._click("savePassage")
        assert self._window is not None
        songs = self._window.findChild(QListWidget, "songPassages")
        assert self._wait_until(songs.isVisible)

    def expect_song_passage(self, number: int, reference: str, text: str) -> None:
        rows = self._list("songPassages")
        rows.setCurrentRow(number - 1)
        assert rows.currentItem().text().split(" · ")[1] == reference
        assert self._window is not None
        passage = self._window.findChild(QPlainTextEdit, "songPassageText")
        assert passage is not None and passage.isVisible()
        assert passage.toPlainText() == text

    def wait_for_only_take(self) -> str:
        assert self._window is not None
        browser = self._window.findChild(QTreeWidget, "takeBrowser")
        assert browser is not None and browser.isVisible()
        assert self._wait_until(
            lambda: browser.topLevelItemCount() > 0 and browser.isEnabled()
        )
        only = browser.topLevelItem(0).child(0).text(0)
        self.expect_takes(only)
        return only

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

    def arrange_song_passage(self, number: int) -> None:
        self._list("songPassages").setCurrentRow(number - 1)
        self._click("arrangeSongPassage")
        assert self._wait_until(self._button("previewArrangement").isEnabled)

    def _choose(self, name: str, choice: str) -> None:
        assert self._window is not None
        field = self._window.findChild(QComboBox, name)
        assert field is not None and field.isVisible() and field.isEnabled()
        field.setCurrentText(choice)
        assert field.currentText() == choice

    def fix_structure(self, structure: str) -> None:
        self._choose("structureAuthority", "Fixed")
        self._choose("fixedStructure", structure)

    def fix_genre(self, genre: str) -> None:
        self._choose("genreAuthority", "Fixed")
        assert self._window is not None
        field = self._window.findChild(QLineEdit, "genreDirection")
        assert field is not None and field.isVisible() and field.isEnabled()
        field.setText(genre)

    def delegate_prompt(self) -> None:
        self._choose("promptAuthority", "Delegated")

    def preview_arrangement(self) -> None:
        self._click("previewArrangement")
        assert self._wait_until(self._button("approveArrangement").isEnabled)

    def expect_terminal_chorus(self, genre: str, verse: str, chorus: str) -> None:
        assert self._window is not None
        preview = self._window.findChild(QPlainTextEdit, "arrangementPreview")
        assert preview is not None and preview.isVisible() and preview.isReadOnly()
        description = preview.toPlainText()
        assert f"Genre · {genre}" in description
        assert "Structure · Single terminal chorus" in description
        assert "Prompt · " in description
        assert description.count("Chorus · ") == 1
        assert "Verse · Lead · Scripture · words 17–18" in description
        assert f"\n{verse}\n" in description
        assert "Chorus · Lead · Scripture · word 19" in description
        assert description.endswith(f"\n{chorus}")

    def approve_arrangement(self) -> tuple[str, str]:
        self._click("approveArrangement")
        assert self._wait_until(self._button("previewArrangement").isEnabled)
        assert not self._button("approveArrangement").isEnabled()
        assert self._window is not None
        preview = self._window.findChild(QPlainTextEdit, "arrangementPreview")
        heading = preview.toPlainText().splitlines()[0]
        label, identity, revision = heading.split(" · ")
        assert label == "Approved arrangement" and revision.startswith("revision ")
        return identity, revision.removeprefix("revision ")

    def _open_objective(self) -> None:
        assert self._window is not None
        tabs = self._window.findChild(QTabWidget, "arrangementDetails")
        assert tabs.tabText(2) == "Production objective" and tabs.isTabVisible(2)
        tabs.setCurrentIndex(2)
        assert self._wait_until(self._button("previewArrangement").isEnabled)

    def save_production_objective(self, count: int, *, automatic_review: bool) -> None:
        self._open_objective()
        assert self._window is not None
        self._window.findChild(QSpinBox, "objectiveCount").setValue(count)
        self._window.findChild(QCheckBox, "objectiveReview").setChecked(
            automatic_review
        )
        self._click("saveObjective")
        assert self._wait_until(self._button("previewArrangement").isEnabled)

    def expect_batch(self, *details: str, enabled: bool = True) -> None:
        self._open_objective()
        assert self._window is not None
        terms = self._window.findChild(QLabel, "batchAuthority")
        assert terms is not None and terms.isVisible(), "Missing batch authority"
        for detail in details:
            assert detail in terms.text(), terms.text()
        assert self._button("commissionRequest").isEnabled() is enabled

    def pause_batch(self) -> None:
        self._click("pauseBatch")
        assert self._wait_until(self._button("previewArrangement").isEnabled)

    def stop_batch(self) -> None:
        self._click("stopBatch")
        assert self._wait_until(self._button("previewArrangement").isEnabled)

    def expect_no_batch_controls(self) -> None:
        assert self._window is not None
        for name in ("pauseBatch", "resumeBatch", "stopBatch"):
            assert not self._window.findChild(QPushButton, name).isVisible()

    def resume_batch(self) -> None:
        self._click("resumeBatch")
        assert self._wait_until(self._button("previewArrangement").isEnabled)

    def start_delegation(self) -> None:
        assert "Delegate" in self._button("commissionRequest").text()
        self._click("commissionRequest")

    def delegate_batch(self) -> None:
        self.start_delegation()
        assert self._wait_until(self._button("previewArrangement").isEnabled)

    def start_next_request(self) -> None:
        assert "Next request" in self._button("commissionRequest").text()
        self._click("commissionRequest")

    def commission_next_request(self) -> None:
        self.start_next_request()
        self.wait_for_generation()

    def expect_production_objective(
        self,
        approval: tuple[str, str],
        generator: str,
        count: int,
        *,
        automatic_review: bool,
    ) -> None:
        self._open_objective()
        assert self._window is not None
        summary = self._window.findChild(QLabel, "savedObjective")
        assert summary.isVisible()
        text = summary.text()
        assert f"{count} performances" in text and generator in text, text
        assert f"{approval[0]} · revision {approval[1]}" in text
        review = "Automatic blind review" if automatic_review else "Manual review"
        assert review in text and "No work authorized" in text, text
        self._window.findChild(QTabWidget, "arrangementDetails").setCurrentIndex(0)

    def authorize_refrain(self, refrain: str) -> None:
        assert self._window is not None
        field = self._window.findChild(QLineEdit, "authorizedRefrain")
        assert field is not None and field.isVisible() and field.isEnabled()
        assert field.text() == ""
        field.setText(refrain)

    def fix_prompt(self, prompt: str) -> None:
        self._choose("promptAuthority", "Fixed")
        assert self._window is not None
        field = self._window.findChild(QPlainTextEdit, "promptDirection")
        assert field is not None and field.isVisible() and field.isEnabled()
        field.setPlainText(prompt)

    def expect_shared_refrain(self, scripture: str, refrain: str, prompt: str) -> None:
        assert self._window is not None
        preview = self._window.findChild(QPlainTextEdit, "arrangementPreview")
        assert preview is not None and preview.isVisible() and preview.isReadOnly()
        description = preview.toPlainText()
        assert f"Prompt · {prompt}\n" in description
        assert f"\n{scripture}\n" in description
        assert description.count(refrain) == 1
        assert description.endswith(f"Custom refrain\n{refrain}")

    def back_to_song_passages(self) -> None:
        self._click("backToSongPassages")

    def offer_pair(self, first: bytes, second: bytes) -> None:
        self._pair(first, second, interrupt=False)

    def interrupt_second_download(self, first: bytes, second: bytes) -> None:
        self._pair(first, second, interrupt=True)

    def _pair(self, first: bytes, second: bytes, *, interrupt: bool) -> None:
        submissions: list[tuple[str, str]] = []
        downloads: list[str] = []

        class Pair(desktop.SpokenPerformance):
            def performance_count(self) -> int:
                return 2

            def submit(
                self, run_id: str, operation_id: str, request: GenerationRequest
            ) -> tuple[GenerationReport, tuple[GeneratedPerformance, ...]]:
                assert not submissions
                submissions.append((run_id, operation_id))
                return GenerationReport(
                    Evidence(Status.SETTLED, "job", ZERO_USD), ("a", "b")
                ), ()

            def retrieve(self, progress: GenerationProgress, result_id: str) -> bytes:
                assert submissions == [
                    (progress.run_id, progress.operation.reservation.operation_id)
                ]
                assert progress.operation.evidence.job_id == "job"
                if result_id == "a":
                    assert not downloads
                    downloads.append("a")
                    return first
                assert result_id == "b"
                if interrupt and "b" not in downloads:
                    downloads.append("b")
                    raise RecoveryFailed("Download interrupted.")
                return second

        self._monkeypatch.setattr(desktop, "SpokenPerformance", Pair)

    def delay_acceptance_and_billing(self, audio: bytes) -> None:
        submitted: list[tuple[str, str, GenerationRequest]] = []
        downloads: list[str] = []

        class Delayed(desktop.SpokenPerformance):
            def submit(
                self, run_id: str, operation_id: str, request: GenerationRequest
            ) -> tuple[GenerationReport, tuple[GeneratedPerformance, ...]]:
                assert not submitted
                submitted.append((run_id, operation_id, request))
                return GenerationReport(Evidence(Status.UNCERTAIN)), ()

            def reconcile(self, progress: GenerationProgress) -> GenerationReport:
                operation = progress.operation
                assert submitted == [
                    (
                        progress.run_id,
                        operation.reservation.operation_id,
                        progress.request,
                    )
                ]
                if operation.evidence.status is Status.UNCERTAIN:
                    assert operation.evidence.job_id is None
                    return GenerationReport(Evidence(Status.ACCEPTED, "job"))
                assert operation.evidence.job_id == "job"
                assert not downloads
                return GenerationReport(None, ("only",))

            def retrieve(self, progress: GenerationProgress, result_id: str) -> bytes:
                assert not downloads
                assert result_id == "only"
                downloads.append(result_id)
                return audio

        self._monkeypatch.setattr(desktop, "SpokenPerformance", Delayed)

    def request_performance(self) -> None:
        self.start_generation()
        self.wait_for_generation()

    def start_generation(self) -> None:
        self._click("generateTake")

    def wait_for_generation(self) -> None:
        assert self._wait_until(self._button("previewArrangement").isEnabled)

    def try_generate_again(self) -> None:
        self._repeat_click("generateTake")

    def _repeat_click(self, name: str) -> None:
        button = self._button(name)
        assert not button.isEnabled()
        processed = Event()

        def click() -> None:
            QTest.mouseClick(button, Qt.MouseButton.LeftButton)
            processed.set()

        QTimer.singleShot(0, click)
        assert self._wait_until(processed.is_set)

    def expect_no_attempts_left(self) -> None:
        assert self._window is not None
        offer = self._window.findChild(QLabel, "generationOffer")
        assert offer.isVisible() and "0 attempts remaining" in offer.text(), (
            offer.text()
        )
        assert not self._button("generateTake").isEnabled()

    def reopen_without_disk_space(self) -> None:
        connect = desktop.connect

        @contextmanager
        def full_disk(path: Path) -> Iterator[Connection]:
            with connect(path) as connection:
                # SQLite clamps this to the existing size. A new BLOB needs more pages.
                connection.execute("PRAGMA max_page_count = 1")
                yield connection

        with self._monkeypatch.context() as workspace:
            workspace.setattr(desktop, "connect", full_disk)
            self.restart()

    def expect_generation_status(self, message: str) -> None:
        assert self._window is not None
        status = self._window.findChild(QLabel, "generationStatus")
        assert self._wait_until(
            lambda: status.isVisible() and message in status.text()
        ), status.text()

    def expect_generation_finished(self) -> None:
        assert self._window is not None
        assert not self._window.findChild(QPushButton, "resumeGeneration").isVisible()

    def expect_resume_unavailable(self) -> None:
        assert self._window is not None
        selected = self._window.findChild(QComboBox, "generationOperation")
        assert "Outstanding" in selected.currentText()
        self.expect_generation_progress("Restore the original generator")
        assert not self._window.findChild(QPushButton, "resumeGeneration").isVisible()

    def resume_generation(self) -> None:
        self.start_resume()
        self.wait_for_generation()

    def start_resume(self) -> None:
        self._click("resumeGeneration")

    def try_resume_again(self) -> None:
        self._repeat_click("resumeGeneration")

    def only_generation_operation(self) -> str:
        (operation,) = self.generation_requests()
        return operation

    def generation_requests(self) -> tuple[str, ...]:
        assert self._window is not None
        requests = self._window.findChild(QComboBox, "generationOperation")
        assert requests.isVisible()
        operations = tuple(
            requests.itemText(i).partition(" · Request ")[2]
            for i in range(requests.count())
        )
        assert all(operations)
        return operations

    def select_generation_request(self, operation: str) -> None:
        assert self._window is not None
        requests = self._window.findChild(QComboBox, "generationOperation")
        assert requests.isEnabled()
        requests.setCurrentIndex(self.generation_requests().index(operation))

    def expect_saved_matching_review(self) -> None:
        evidence = self._open_saved_review()
        assert "Outcome: Matches arrangement" in evidence, evidence

    def expect_screening(self, *lines: str) -> None:
        assert self._window is not None
        panel = self._window.findChild(QPlainTextEdit, "reviewEvidence")
        assert panel.isVisible()
        evidence = panel.toPlainText().splitlines()
        for line in lines:
            assert line in evidence, evidence

    def expect_saved_review(self, evidence: str) -> None:
        assert self._open_saved_review() == evidence

    def _open_saved_review(self) -> str:
        assert self._window is not None
        history = self._window.findChild(QListWidget, "reviewHistory")
        assert history.count() == 1
        history.setCurrentRow(0)
        self._click("openHistoryReview")
        self._expect_review_status("Saved review opened.")
        return self._window.findChild(QPlainTextEdit, "reviewEvidence").toPlainText()

    def generate_first_of_pair(self) -> str:
        assert self._window is not None
        self._click("generateTake")
        assert self._wait_until(self._button("previewArrangement").isEnabled)
        status = self._window.findChild(QLabel, "generationStatus").text()
        assert "1 of 2 recordings available" in status, status
        return status.removeprefix("Saved take ").split()[0]

    def expect_generation_progress(self, *details: str) -> None:
        assert self._window is not None
        progress = self._window.findChild(QLabel, "generationProgress")
        assert progress is not None and progress.isVisible()
        for detail in details:
            assert detail in progress.text(), progress.text()

    def resume_pair(self) -> tuple[str, str]:
        assert self._window is not None
        self._click("resumeGeneration")
        assert self._wait_until(self._button("previewArrangement").isEnabled)
        status = self._window.findChild(QLabel, "generationStatus").text()
        assert status.startswith("Saved takes "), status
        first, second = status.removeprefix("Saved takes ").split(" · ")[0].split(", ")
        return first, second

    def generate_pair(self) -> tuple[str, str]:
        assert self._window is not None
        self._click("generateTake")
        assert self._wait_until(self._button("previewArrangement").isEnabled)
        status = self._window.findChild(QLabel, "generationStatus").text()
        assert status.startswith("Saved takes "), status
        first, second = status.removeprefix("Saved takes ").split(", ")
        return first, second

    def use_local_voice(self, recording: bytes) -> None:
        self._spoken: list[str] = []

        def speak(text: str) -> bytes:
            self._spoken.append(text)
            self._started.set()
            assert self._release.wait(15)
            return recording

        self._monkeypatch.setattr(desktop, "speak", speak)

    def set_run_cap_cents(self, cap: int) -> None:
        assert self._window is not None
        field = self._window.findChild(QSpinBox, "runCapCents")
        assert field is not None and field.isVisible() and field.isEnabled()
        field.setValue(cap)

    def inspect_estimate(
        self, amount: str, *, generator: str, settings: str, prompt: str, lyrics: str
    ) -> None:
        assert self._window is not None
        assert not self._button("generateTake").isEnabled()
        preview = self._request_text()
        text = self._window.findChild(QLabel, "generationOffer").text()
        assert "1 attempt remaining" in text and f"{amount} estimate" in text, text
        assert "actual charge may differ" in text
        assert self._button("generateTake").isEnabled()
        assert (
            self._button("generateTake").text()
            == f"Authorize 1 performance · {amount} estimate"
        )
        assert f"{generator} · 1 performance" in preview, preview
        assert settings in preview and prompt in preview and lyrics in preview, preview

    def inspect_request(self) -> None:
        preview = self._request_text()
        assert "Muted brass" in preview
        assert "Vocal preference · female" in preview

    def _request_text(self) -> str:
        assert self._window is not None
        tabs = self._window.findChild(QTabWidget, "arrangementDetails")
        tabs.setCurrentIndex(1)
        preview = self._window.findChild(QPlainTextEdit, "requestPreview")
        assert preview.isVisible()
        return preview.toPlainText()

    def expect_pair_offer(self, *, remaining: int, enabled: bool) -> None:
        assert self._window is not None
        text = self._window.findChild(QLabel, "generationOffer").text()
        assert "2 performances" in text and "$0.09 maximum" in text, text
        assert f"{remaining} attempt" in text, text
        assert self._button("generateTake").isEnabled() is enabled

    def expect_run_budget(
        self,
        cap: str,
        spent: str,
        reserved: str,
        available: str,
        *,
        calculated: str = "$0.00",
    ) -> None:
        assert self._window is not None
        text = self._window.findChild(QLabel, "generationOffer").text()
        assert f"{cap} cap" in text and f"{spent} settled" in text, text
        assert f"{calculated} calculated" in text, text
        assert f"{reserved} reserved" in text and f"{available} available" in text, text
        assert not self._window.findChild(QSpinBox, "runCapCents").isEnabled()

    def allow_attempts_per_song(self, attempts: int) -> None:
        assert self._window is not None
        field = self._window.findChild(QSpinBox, "attemptsPerSong")
        assert field is not None and field.isVisible() and field.isEnabled()
        field.setValue(attempts)

    def expect_offline_offer(self, *, remaining: int, performances: int = 1) -> None:
        assert self._window is not None
        offer = self._window.findChild(QLabel, "generationOffer")
        assert offer is not None and offer.isVisible()
        assert f"{performances} spoken performance" in offer.text(), offer.text()
        assert "$0.00 maximum" in offer.text()
        assert "$0.00 available" in offer.text()
        expected = (
            "1 attempt remaining"
            if remaining == 1
            else f"{remaining} attempts remaining"
        )
        assert expected in offer.text(), offer.text()
        assert self._button("generateTake").isEnabled() == (remaining >= performances)

    def generate_spoken_take(self) -> str:
        assert self._window is not None
        self._click("generateTake")
        status = self._window.findChild(QLabel, "generationStatus")
        assert "Generating" in status.text()
        return self.wait_for_saved_take()

    def wait_for_saved_take(self) -> str:
        assert self._window is not None
        status = self._window.findChild(QLabel, "generationStatus")
        assert self._wait_until(self._button("previewArrangement").isEnabled)
        assert self._wait_until(lambda: status.text().startswith("Saved take ")), (
            status.text()
        )
        return status.text().removeprefix("Saved take ")

    def expect_spoken_words(self, *lines: str) -> None:
        assert self._spoken == ["\n".join(lines)]

    def expect_generation_refused(self, reason: str) -> None:
        assert self._window is not None
        before = tuple(self._spoken)
        self.request_performance()
        status = self._window.findChild(QLabel, "generationStatus").text()
        assert status == reason, status
        assert tuple(self._spoken) == before

    def review_generated_recordings_automatically(self) -> None:
        assert self._window is not None
        option = self._window.findChild(QCheckBox, "automaticReview")
        assert option is not None and option.isVisible() and not option.isChecked()
        assert option.text() == "Review generated recordings automatically"
        option.click()

    def expect_automatic_review_saved(self) -> None:
        assert self._window is not None
        status = self._window.findChild(QLabel, "automaticReviewStatus")
        assert self._wait_until(
            lambda: status.isVisible() and "Blind review saved" in status.text()
        )

    def audition_saved_omission(self, word: str) -> str:
        evidence = self._open_saved_review()
        assert f"Missing word: {word}" in evidence
        self._click("playFinding")
        self._expect_review_status("Playing audition window.")
        return evidence

    def expect_listens(self, count: int) -> None:
        assert self._listener is not None and self._listener.calls == count

    def listener_hears(self, words: str) -> None:
        self._listener = RecordedListener(
            tuple(
                ObservedWord(
                    word,
                    WordTiming(i * 200, i * 200 + 150, TimingPrecision.APPROXIMATE),
                )
                for i, word in enumerate(words.split())
            )
        )

    @contextmanager
    def while_generating_spoken_take(self) -> Iterator["QtPassagesDriver"]:
        self._release.clear()
        try:
            self._click("generateTake")
            assert self._wait_until(self._started.is_set)
            with self.another_session() as editor:
                yield editor
        finally:
            self._release.set()

    def expect_spoken_request(self, approved_prompt: str, lyrics: str) -> None:
        assert self._window is not None
        arrangement = self._window.findChild(QPlainTextEdit, "takeArrangement")
        text = arrangement.document().toRawText().replace("\u2029", "\n")
        assert f"Approved prompt\n{approved_prompt}\n" in text, text
        assert "Prompt not sent" in text
        assert "macOS speech" in text and "22050" in text
        assert f"Lyrics sent\n{lyrics}" in text

    def review_original(
        self,
        take_id: str,
        approval: tuple[str, str],
        operation: str,
        *,
        prompt: str,
        missing_word: str | None = None,
    ) -> str:
        assert self._window is not None
        revisions = self._window.findChild(QComboBox, "audioRevisions")
        assert revisions.currentText() == "Original"
        original = revisions.currentData()
        request = self._window.findChild(
            QPlainTextEdit, "takeArrangement"
        ).toPlainText()
        assert f"Operation · {operation}" in request.splitlines()
        assert f"Approved prompt\n{prompt}\nPrompt sent verbatim" in request
        evidence = self._review_selected_take()
        lines = evidence.splitlines()
        identity, revision = approval
        assert f"Take: {take_id}" in lines
        assert f"Audio revision: {original}" in lines
        assert f"Arrangement: {identity} (revision {revision})" in lines
        if missing_word is None:
            assert "Outcome: Matches arrangement" in lines
        else:
            assert "Outcome: Omitted lyrics" in lines
            assert f"Missing word: {missing_word}" in lines
        return evidence

    def review_and_expect_match(self) -> None:
        evidence = self._review_selected_take()
        assert "Outcome: Matches arrangement" in evidence, evidence

    def _review_selected_take(self) -> str:
        assert self._window is not None
        self._click("reviewSelectedTake")
        self._expect_review_status("Review saved.")
        return self._window.findChild(QPlainTextEdit, "reviewEvidence").toPlainText()

    def _preference(self) -> QComboBox:
        self._click("settings")
        assert self._window is not None
        choices = self._window.findChild(QComboBox, "preferredGenerator")
        assert choices is not None and choices.isVisible()
        return choices

    def expect_preference(self, label: str) -> None:
        assert self._preference().currentText() == label
        self._click("cancelPreference")

    def choose_generator(self, label: str) -> None:
        choices = self._preference()
        choices.setCurrentText(label)
        assert choices.currentText() == label
        self._click("savePreference")

    def lose_second_speech_reply(self) -> None:
        submissions: list[str] = []

        class Interrupted(desktop.SpokenPerformance):
            def submit(
                self, run_id: str, operation_id: str, request: GenerationRequest
            ) -> tuple[GenerationReport, tuple[GeneratedPerformance, ...]]:
                submissions.append(operation_id)
                if len(submissions) == 2:
                    return GenerationReport(None), ()
                return super().submit(run_id, operation_id, request)

        self._monkeypatch.setattr(desktop, "SpokenPerformance", Interrupted)

    def expect_prepared_request(
        self, lyrics: str, prompt: str, vocal: str, performances: int
    ) -> None:
        assert self._window is not None
        tabs = self._window.findChild(QTabWidget, "arrangementDetails")
        assert tabs is not None and tabs.isTabVisible(1)
        assert tabs.tabText(1) == "Request preview"
        approved = self._window.findChild(QPlainTextEdit, "arrangementPreview")
        revision = approved.toPlainText().splitlines()[0]
        tabs.setCurrentIndex(1)
        preview = self._window.findChild(QPlainTextEdit, "requestPreview")
        assert preview.isVisible() and preview.isReadOnly()
        text = preview.document().toRawText().replace("\u2029", "\n")
        assert revision in text
        assert f"mureka-o2 · {performances} performances" in text
        assert f"Vocal preference · {vocal}" in text
        assert text.endswith(f"Prompt\n{prompt}\n\nLyrics\n{lyrics}")
        assert not self._button("generateTake").isEnabled()
        assert self._window.findChild(QSpinBox, "attemptsPerSong").isEnabled()

    def expect_request_conflict(self, *details: str) -> None:
        assert self._window is not None
        offer = self._window.findChild(QLabel, "generationOffer")
        assert offer.isVisible()
        for detail in details:
            assert detail in offer.text(), offer.text()
        tabs = self._window.findChild(QTabWidget, "arrangementDetails")
        assert not tabs.isTabVisible(1)
        assert not self._button("generateTake").isEnabled()
        assert self._window.findChild(QSpinBox, "attemptsPerSong").isEnabled()

    def expect_mureka_blocked(self, remaining: int) -> None:
        assert self._window is not None
        offer = self._window.findChild(QLabel, "generationOffer")
        assert offer.isVisible()
        assert "Mureka" in offer.text() and "unavailable" in offer.text(), offer.text()
        assert "2 performances" in offer.text() and "Maximum unknown" in offer.text()
        assert "$0.00 cap" in offer.text() and "$0.00 settled" in offer.text()
        assert "$0.00 reserved" in offer.text()
        assert f"{remaining} attempt remaining" in offer.text()
        tabs = self._window.findChild(QTabWidget, "arrangementDetails")
        tabs.setCurrentIndex(1)
        preview = self._window.findChild(QPlainTextEdit, "requestPreview")
        assert preview.isVisible() and "Begin again today." in preview.toPlainText()
        assert not self._button("generateTake").isEnabled()

    def _key_group(self, provider: str) -> QGroupBox:
        self._preference()
        assert self._window is not None
        for group in self._window.findChildren(QGroupBox):
            if group.isVisible() and group.title().startswith(f"{provider} API key"):
                return group
        raise AssertionError(f"No visible key controls for {provider}")

    def expect_key_status(self, status: str, *, provider: str = "Mureka") -> None:
        group = self._key_group(provider)
        message = group.findChild(QLabel, "credentialStatus")
        assert message.isVisible() and status in message.text(), message.text()
        for label in group.findChildren(QLabel):
            if label.wordWrap():
                assert label.height() >= label.heightForWidth(label.width()), (
                    label.text()
                )
        if "unavailable" in status:
            assert not group.findChild(QPushButton, "saveKey").isEnabled()
            assert not group.findChild(QPushButton, "removeKey").isEnabled()
        self._click("cancelPreference")

    def enter_key(
        self, value: str, *, provider: str = "Mureka", confirm: bool = True
    ) -> None:
        group = self._key_group(provider)

        def enter(
            parent: QWidget, title: str, prompt: str, mode: QLineEdit.EchoMode
        ) -> tuple[str, bool]:
            assert mode == QLineEdit.EchoMode.Password
            assert f"{provider} API key" in title
            assert "all workspaces" in prompt and "closed" in prompt
            return value, confirm

        with self._monkeypatch.context() as dialog:
            dialog.setattr(QInputDialog, "getText", enter)
            group.findChild(QPushButton, "saveKey").click()
        self._click("cancelPreference")

    def remove_key(self, *, provider: str = "Mureka", confirm: bool = True) -> None:
        group = self._key_group(provider)

        def answer(
            parent: QWidget, title: str, prompt: str, **options: object
        ) -> QMessageBox.StandardButton:
            assert f"{provider} API key" in title
            assert "all workspaces" in prompt and "closed" in prompt
            return (
                QMessageBox.StandardButton.Yes
                if confirm
                else QMessageBox.StandardButton.No
            )

        with self._monkeypatch.context() as dialog:
            dialog.setattr(QMessageBox, "question", answer)
            group.findChild(QPushButton, "removeKey").click()
        self._click("cancelPreference")
