from collections.abc import Callable, Iterator
from dataclasses import replace
from unittest.mock import Mock

import pytest
from PySide6.QtCore import QObject, Signal
from PySide6.QtWidgets import (
    QApplication,
    QInputDialog,
    QLabel,
    QLineEdit,
    QListWidget,
    QMessageBox,
    QPlainTextEdit,
    QPushButton,
)

from bible_music.app.passage_planning.commands import DeletePassagePlanCommand
from bible_music.app.passage_planning.errors import (
    OutstandingGeneration,
    PassagePlanNotFound,
    PassageStorageError,
)
from bible_music.app.passage_planning.queries import (
    ListPassagesQuery,
    PreviewPassagePlanDeletionQuery,
)
from bible_music.app.passage_planning.views import (
    ListPassagesView,
    PassagePlanDeletionView,
    SavedPassageView,
    SavedSongPassageView,
)
from bible_music.app.take_review.commands import SetRecordingLimitCommand
from bible_music.app.take_review.errors import TakeReviewStorageError
from bible_music.app.take_review.views import (
    PassageRecordingUsageView,
    RecordingStorageView,
)
from bible_music.app.views import DeletionImpactView
from bible_music.desktop_adapter.arrangement_presenter import (
    ArrangementGateway,
    ArrangementPresenter,
)
from bible_music.desktop_adapter.generation_presenter import GenerationInspection, Offer
from bible_music.desktop_adapter.passage_planner import PassagePlanner
from bible_music.desktop_adapter.passage_presenter import (
    PassageGateway,
    PassagePresenter,
)
from bible_music.desktop_adapter.passages import PassagesWindow
from bible_music.desktop_adapter.settings import SettingsActions
from bible_music.desktop_adapter.take_review import TakeReviewWindow
from bible_music.desktop_adapter.take_review_gateway_contract import (
    AudioPlayback,
    SongPassageTakes,
    TakeReviewGateway,
)
from bible_music.desktop_adapter.take_review_presenter import TakeReviewPresenter
from bible_music.domain.scripture import (
    PassagePlanRevision,
    ScriptureRange,
    SongPassage,
)
from tests.fixtures.arrangement_presentations import JAZZ_CHORUS
from tests.fixtures.generation_presentations import completed_generation

pytestmark = [pytest.mark.component, pytest.mark.q2]

PLAN = SavedPassageView(
    "plan",
    "1",
    "edition",
    "Example 1:1–3",
    "Studio translation",
    5,
    30,
    (
        SavedSongPassageView(5, 16, True, "Example 1:1", "We sing with joy."),
        SavedSongPassageView(
            16, 30, False, "Example 1:2–3", "We remember these words."
        ),
    ),
)
EARLIER = SavedPassageView(
    "earlier",
    "2",
    "edition",
    "Example 2:1",
    "Another translation",
    35,
    42,
    (SavedSongPassageView(35, 42, False, "Example 2:1", "Remember the words."),),
)


class Listening(QObject):
    status = Signal(str)
    drained = Signal()
    saved = Signal(object, object)

    def __init__(self) -> None:
        super().__init__()
        self.wake = Mock()
        self.request_close = Mock(return_value=True)


class Workspace:
    def __init__(self) -> None:
        self.passages = (PLAN, EARLIER)
        self.opened_songs: list[SongPassage] = []
        self.opened_existing_takes: list[frozenset[SongPassage]] = []
        self.unavailable = False
        self.browse_finished: Callable[[], None] | None = None
        self.hold_browse = False
        self.automatic = Listening()
        self.review: TakeReviewWindow | None = None
        self.recording_storage = Mock(
            return_value=RecordingStorageView(
                180,
                200,
                20,
                0,
                5000,
                (
                    PassageRecordingUsageView("plan", "0", 10),
                    PassageRecordingUsageView("plan", "1", 104),
                ),
            )
        )
        self.set_recording_limit = Mock()
        self.deletion = Mock()
        self.planning = Mock(spec_set=PassageGateway)
        self.arranging = Mock(spec_set=ArrangementGateway)
        self.deletion.preview.return_value = PassagePlanDeletionView(
            DeletionImpactView((), (), (), (), (), (), (), 0), "reviewed"
        )

    def list_passages(self, query: ListPassagesQuery) -> ListPassagesView:
        if self.unavailable:
            raise PassageStorageError("Could not read saved passage plans.")
        return ListPassagesView(self.passages)

    def open_song_passage(self, passage: SongPassage) -> TakeReviewWindow:
        self.opened_songs.append(passage)
        return self._make_review()

    def open_existing_takes(
        self, saved_song_passages: frozenset[SongPassage]
    ) -> TakeReviewWindow:
        self.opened_existing_takes.append(saved_song_passages)
        return self._make_review()

    def _make_review(self) -> TakeReviewWindow:

        def browse(
            on_success: Callable[[tuple[SongPassageTakes, ...]], None],
            on_error: Callable[[str], None],
        ) -> None:
            if self.hold_browse:
                self.browse_finished = lambda: on_success(())
            else:
                on_success(())

        gateway = Mock(
            spec=TakeReviewGateway,
            browse_takes=Mock(side_effect=browse),
            listener_available=Mock(return_value=False),
        )
        self.review = TakeReviewWindow(
            TakeReviewPresenter(
                gateway,
                Mock(spec=AudioPlayback),
                keeper_gateway=Mock(keepers_available=Mock(return_value=False)),
            )
        )
        return self.review


@pytest.fixture
def workspace_screen(
    qt_app: QApplication,
) -> Iterator[tuple[PassagesWindow, Workspace]]:
    workspace = Workspace()
    planner = PassagePlanner(PassagePresenter(workspace.planning))
    screen = PassagesWindow(
        workspace.list_passages,
        planner,
        open_existing_takes=workspace.open_existing_takes,
        open_song_passage=workspace.open_song_passage,
        recording_storage=workspace.recording_storage,
        set_recording_limit=workspace.set_recording_limit,
        deletion=workspace.deletion,
        arranging=ArrangementPresenter(workspace.arranging),
        settings=SettingsActions(Mock(), Mock(), ()),
        reviews=workspace.automatic,
    )
    screen.show()
    try:
        yield screen, workspace
    finally:
        screen.close()
        screen.deleteLater()


def test_producer_opens_a_song_passage_with_its_exact_saved_plan_revision(
    workspace_screen: tuple[PassagesWindow, Workspace],
) -> None:
    screen, workspace = workspace_screen
    sources = screen.findChild(QListWidget, "sourcePassages")
    assert sources.wordWrap()
    assert sources.item(0).text() == (
        "Example 1:1–3 · Studio translation\nKeepers selected · 1 of 2"
    )
    assert sources.item(1).text() == (
        "Example 2:1 · Another translation\nKeepers selected · 0 of 1"
    )

    screen.findChild(QPushButton, "openSourcePassage").click()
    workspace_usage = screen.findChild(QLabel, "workspaceRecordingUsage")
    assert workspace_usage.wordWrap()
    assert "180 bytes used" in workspace_usage.text()
    assert "20 bytes available" in workspace_usage.text()
    assert "5,000 bytes free on disk" in workspace_usage.text()
    assert (
        screen.findChild(QLabel, "passageRecordingUsage").text()
        == "Recordings · 104 bytes used"
    )
    songs = screen.findChild(QListWidget, "songPassages")
    assert songs.currentRow() == 0
    assert songs.item(0).text() == "Song passage 1 · Example 1:1 · Keeper selected"
    text = screen.findChild(QPlainTextEdit, "songPassageText")
    assert text.isReadOnly()
    assert text.toPlainText() == "We sing with joy."
    songs.setCurrentRow(-1)
    assert text.toPlainText() == ""
    songs.setCurrentRow(1)
    assert text.toPlainText() == "We remember these words."
    screen.findChild(QPushButton, "openSongPassage").click()
    (song,) = workspace.opened_songs
    assert song == SongPassage(
        PassagePlanRevision("plan", "1"), ScriptureRange("edition", 16, 30)
    )
    assert workspace.review is not None and workspace.review.isVisible()
    assert screen.close()


def test_existing_takes_excludes_exact_song_passages_with_saved_plans(
    workspace_screen: tuple[PassagesWindow, Workspace],
    qt_wait: Callable[[Callable[[], bool]], bool],
) -> None:
    screen, workspace = workspace_screen
    screen.findChild(QPushButton, "openSourcePassage").click()
    screen.findChild(QPushButton, "backToPassages").click()
    screen.findChild(QPushButton, "existingTakes").click()
    (planned,) = workspace.opened_existing_takes
    assert planned == frozenset(
        {
            SongPassage(
                PassagePlanRevision("plan", "1"), ScriptureRange("edition", 5, 16)
            ),
            SongPassage(
                PassagePlanRevision("plan", "1"), ScriptureRange("edition", 16, 30)
            ),
            SongPassage(
                PassagePlanRevision("earlier", "2"), ScriptureRange("edition", 35, 42)
            ),
        }
    )
    assert workspace.review is not None
    workspace.passages = (PLAN,)
    workspace.review.close()
    sources = screen.findChild(QListWidget, "sourcePassages")
    assert qt_wait(lambda: sources.count() == 1)
    assert screen.findChild(QLabel, "passagesHeading").isVisible()


def test_passage_with_no_recordings_shows_zero_bytes(
    workspace_screen: tuple[PassagesWindow, Workspace],
) -> None:
    screen, _ = workspace_screen
    screen.findChild(QListWidget, "sourcePassages").setCurrentRow(1)
    screen.findChild(QPushButton, "openSourcePassage").click()

    assert (
        screen.findChild(QLabel, "passageRecordingUsage").text()
        == "Recordings · 0 bytes used"
    )


def test_producer_sees_keeper_progress_after_returning_from_review(
    workspace_screen: tuple[PassagesWindow, Workspace],
    qt_wait: Callable[[Callable[[], bool]], bool],
) -> None:
    screen, workspace = workspace_screen
    sources = screen.findChild(QListWidget, "sourcePassages")
    screen.findChild(QPushButton, "openSourcePassage").click()
    songs = screen.findChild(QListWidget, "songPassages")
    songs.setCurrentRow(1)
    screen.findChild(QPushButton, "openSongPassage").click()
    workspace.passages = (
        EARLIER,
        replace(
            PLAN,
            song_passages=(
                PLAN.song_passages[0],
                replace(PLAN.song_passages[1], has_keeper=True),
            ),
        ),
    )
    assert workspace.review is not None
    workspace.review.close()
    assert qt_wait(lambda: songs.item(1).text().endswith("Keeper selected"))
    screen.findChild(QPushButton, "backToPassages").click()
    assert sources.item(1).text().endswith("Keepers selected · 2 of 2")


def test_passage_plan_deletion_is_unavailable_during_take_work(
    workspace_screen: tuple[PassagesWindow, Workspace],
    qt_wait: Callable[[Callable[[], bool]], bool],
) -> None:
    screen, workspace = workspace_screen
    workspace.hold_browse = True
    screen.findChild(QPushButton, "openSourcePassage").click()
    delete = screen.findChild(QPushButton, "deletePassagePlan")
    assert delete.isEnabled()

    screen.findChild(QPushButton, "openSongPassage").click()

    assert not delete.isEnabled()
    delete.click()
    workspace.deletion.preview.assert_not_called()
    assert workspace.review is not None and not workspace.review.close()
    assert not delete.isEnabled()
    assert workspace.browse_finished is not None
    workspace.browse_finished()
    assert qt_wait(delete.isEnabled)


def test_a_plan_already_deleted_disappears_when_preview_is_requested(
    workspace_screen: tuple[PassagesWindow, Workspace],
) -> None:
    screen, workspace = workspace_screen
    screen.findChild(QPushButton, "openSourcePassage").click()
    workspace.passages = (EARLIER,)
    workspace.deletion.preview.side_effect = PassagePlanNotFound("Plan unavailable.")
    screen.findChild(QPushButton, "deletePassagePlan").click()
    assert screen.findChild(QListWidget, "sourcePassages").isVisible()
    assert screen.findChild(QLabel, "passagesStatus").text() == "Plan unavailable."
    workspace.deletion.delete.assert_not_called()


def test_blocked_plan_deletion_identifies_the_song_to_resume(
    workspace_screen: tuple[PassagesWindow, Workspace],
) -> None:
    screen, workspace = workspace_screen
    screen.findChild(QPushButton, "openSourcePassage").click()
    workspace.deletion.preview.side_effect = OutstandingGeneration(16)
    screen.findChild(QPushButton, "deletePassagePlan").click()
    status = screen.findChild(QLabel, "passagesStatus")
    assert "Song passage 2" in status.text()
    assert "Resume generation" in status.text()
    workspace.deletion.delete.assert_not_called()


def test_outstanding_work_without_a_matching_song_still_blocks_deletion(
    workspace_screen: tuple[PassagesWindow, Workspace],
) -> None:
    screen, workspace = workspace_screen
    screen.findChild(QPushButton, "openSourcePassage").click()
    workspace.deletion.preview.side_effect = OutstandingGeneration(14)
    screen.findChild(QPushButton, "deletePassagePlan").click()
    status = screen.findChild(QLabel, "passagesStatus")
    assert status.text() == "This passage plan is needed for outstanding generation."
    workspace.deletion.delete.assert_not_called()


def test_producer_can_cancel_passage_deletion_and_retry_after_a_failure(
    workspace_screen: tuple[PassagesWindow, Workspace], monkeypatch: pytest.MonkeyPatch
) -> None:
    screen, workspace = workspace_screen
    screen.findChild(QPushButton, "openSourcePassage").click()
    delete = screen.findChild(QPushButton, "deletePassagePlan")
    choices = iter((QMessageBox.StandardButton.Cancel, QMessageBox.StandardButton.Yes))

    def choose(dialog: QMessageBox) -> int:
        dialog.button(next(choices)).click()
        return dialog.result()

    monkeypatch.setattr(QMessageBox, "exec", choose)

    delete.click()
    workspace.deletion.preview.assert_called_once_with(
        PreviewPassagePlanDeletionQuery(PassagePlanRevision("plan", "1"))
    )
    workspace.deletion.delete.assert_not_called()
    assert delete.isVisible()

    workspace.deletion.delete.side_effect = PassageStorageError(
        "Could not delete production data."
    )
    delete.click()

    workspace.deletion.delete.assert_called_once_with(
        DeletePassagePlanCommand(PassagePlanRevision("plan", "1"), "reviewed")
    )
    assert (
        screen.findChild(QLabel, "passagesStatus").text()
        == "Could not delete production data."
    )
    assert delete.isVisible() and delete.isEnabled()


def test_producer_sees_a_workspace_read_failure_and_can_return_to_passages(
    workspace_screen: tuple[PassagesWindow, Workspace],
) -> None:
    screen, workspace = workspace_screen
    screen.findChild(QPushButton, "openSourcePassage").click()
    workspace.unavailable = True
    screen.findChild(QPushButton, "backToPassages").click()
    status = screen.findChild(QLabel, "passagesStatus")
    assert status.isVisible() and status.wordWrap()
    assert status.text() == "Could not read saved passage plans."
    workspace.unavailable = False
    screen.show_home()
    assert not status.isVisible()


def test_recording_limit_dialog_preserves_the_limit_until_a_valid_save(
    workspace_screen: tuple[PassagesWindow, Workspace], monkeypatch: pytest.MonkeyPatch
) -> None:
    screen, workspace = workspace_screen
    edit = screen.findChild(QPushButton, "setRecordingLimit")
    status = screen.findChild(QLabel, "passagesStatus")
    usage = screen.findChild(QLabel, "workspaceRecordingUsage")
    answers = Mock(
        side_effect=[
            ("250", False),
            ("a hundred", True),
            ("90", True),
            ("", True),
            ("", False),
        ]
    )
    monkeypatch.setattr(QInputDialog, "getText", answers)

    edit.click()
    assert answers.call_args.kwargs["text"] == "200"
    workspace.set_recording_limit.assert_not_called()
    edit.click()
    assert status.isVisible()
    assert status.text() == "Enter the recording limit as a whole number of bytes."
    workspace.set_recording_limit.assert_not_called()

    workspace.set_recording_limit.side_effect = TakeReviewStorageError(
        "Could not save limit."
    )
    edit.click()
    workspace.set_recording_limit.assert_called_once_with(SetRecordingLimitCommand(90))
    assert status.text() == "Could not save limit."
    assert "200 byte limit" in usage.text()

    workspace.set_recording_limit.side_effect = None
    workspace.set_recording_limit.return_value = RecordingStorageView(
        180, None, None, 0, None, ()
    )
    edit.click()
    assert workspace.set_recording_limit.call_args.args == (
        SetRecordingLimitCommand(None),
    )
    assert not status.isVisible()
    assert usage.text() == "Recordings · 180 bytes used · No recording limit"
    edit.click()
    assert answers.call_args.kwargs["text"] == ""


def test_passages_shows_the_overage_after_saving_an_admitted_take(
    workspace_screen: tuple[PassagesWindow, Workspace],
) -> None:
    screen, workspace = workspace_screen
    workspace.recording_storage.return_value = RecordingStorageView(
        220, 200, 0, 20, 5000, ()
    )
    screen.show_home()
    assert "20 bytes over" in screen.findChild(QLabel, "workspaceRecordingUsage").text()


def test_recording_usage_failure_still_allows_opening_a_passage(
    workspace_screen: tuple[PassagesWindow, Workspace],
) -> None:
    screen, workspace = workspace_screen
    workspace.recording_storage.side_effect = TakeReviewStorageError(
        "Could not read usage."
    )
    screen.show_home()
    assert (
        screen.findChild(QLabel, "workspaceRecordingUsage").text()
        == "Could not read usage."
    )
    screen.findChild(QPushButton, "openSourcePassage").click()
    assert (
        screen.findChild(QLabel, "passageRecordingUsage").text()
        == "Recording usage unavailable."
    )


def test_closing_workspace_waits_for_the_open_review(
    workspace_screen: tuple[PassagesWindow, Workspace],
    qt_wait: Callable[[Callable[[], bool]], bool],
) -> None:
    screen, workspace = workspace_screen
    workspace.hold_browse = True
    screen.findChild(QPushButton, "existingTakes").click()
    assert not screen.close()
    assert screen.isVisible()
    assert workspace.browse_finished is not None
    workspace.browse_finished()
    assert qt_wait(lambda: not screen.isVisible())


def test_arranging_uses_only_the_selected_song_from_the_saved_plan(
    workspace_screen: tuple[PassagesWindow, Workspace],
) -> None:
    screen, workspace = workspace_screen
    screen.findChild(QPushButton, "openSourcePassage").click()
    songs = screen.findChild(QListWidget, "songPassages")
    arrange = screen.findChild(QPushButton, "arrangeSongPassage")
    songs.setCurrentRow(-1)
    assert not arrange.isEnabled()
    songs.setCurrentRow(1)
    assert arrange.isEnabled()
    arrange.click()
    song, loaded, _ = workspace.arranging.latest.call_args.args
    loaded(None)
    assert song == SongPassage(
        PassagePlanRevision("plan", "1"), ScriptureRange("edition", 16, 30)
    )
    screen.findChild(QPushButton, "backToSongPassages").click()
    assert songs.isVisible()
    assert songs.currentRow() == 1


def test_closing_the_workspace_waits_for_the_pending_arrangement_lookup(
    workspace_screen: tuple[PassagesWindow, Workspace],
) -> None:
    screen, workspace = workspace_screen
    screen.findChild(QPushButton, "openSourcePassage").click()
    screen.findChild(QListWidget, "songPassages").setCurrentRow(1)
    screen.findChild(QPushButton, "arrangeSongPassage").click()

    assert not screen.findChild(QPushButton, "backToSongPassages").isEnabled()
    assert not screen.close()
    assert screen.isVisible()
    _, _, failed = workspace.arranging.latest.call_args.args
    failed("Unavailable.")
    assert not screen.isVisible()


def test_workspace_waits_for_a_pending_boundary_proposal_before_closing(
    workspace_screen: tuple[PassagesWindow, Workspace],
) -> None:
    screen, workspace = workspace_screen
    screen.findChild(QPushButton, "newPassage").click()
    screen.findChild(QLineEdit, "scriptureReference").setText("Example 1:1")
    screen.findChild(QPushButton, "proposeSongBoundaries").click()

    assert not screen.close()
    assert screen.isVisible()
    _, _, failed = workspace.planning.propose.call_args.args
    failed("Artist unavailable.")
    assert not screen.isVisible()


def test_generating_refreshes_both_workspace_and_song_plan_recording_totals(
    workspace_screen: tuple[PassagesWindow, Workspace],
) -> None:
    screen, workspace = workspace_screen
    screen.findChild(QPushButton, "openSourcePassage").click()
    screen.findChild(QPushButton, "arrangeSongPassage").click()
    workspace.arranging.inspect_generation.side_effect = (
        lambda song, approval, loaded, failed: loaded(
            GenerationInspection(Offer("free", 2, 0, None), ())
        )
    )
    workspace.arranging.latest.call_args.args[1](JAZZ_CHORUS)
    screen.findChild(QPushButton, "generateTake").click()
    workspace.recording_storage.return_value = RecordingStorageView(
        220, 200, 0, 20, 5000, (PassageRecordingUsageView("plan", "1", 144),)
    )
    workspace.arranging.generate.call_args.args[3](
        completed_generation(("first", "second"), 2)
    )
    assert "20 bytes over" in screen.findChild(QLabel, "workspaceRecordingUsage").text()
    screen.findChild(QPushButton, "backToSongPassages").click()
    assert "144 bytes used" in screen.findChild(QLabel, "passageRecordingUsage").text()


def test_workspace_discovers_requested_listens_on_open_and_waits_for_an_active_review_on_close(
    workspace_screen: tuple[PassagesWindow, Workspace],
) -> None:
    screen, workspace = workspace_screen
    workspace.automatic.wake.assert_called_once_with()
    status = screen.findChild(QLabel, "automaticReviewStatus")
    assert not status.isVisible()
    workspace.automatic.status.emit("Listening locally")
    assert status.isVisible() and status.text() == "Listening locally"
    workspace.automatic.request_close.side_effect = [False, True]
    assert not screen.close()
    workspace.automatic.drained.emit()
    assert not screen.isVisible()
