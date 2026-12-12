from collections.abc import Callable, Iterator
from dataclasses import replace
from unittest.mock import Mock

import pytest
from PySide6.QtWidgets import QApplication, QLabel, QListWidget, QPushButton

from bible_music.app.passage_planning.errors import PassageStorageError
from bible_music.app.passage_planning.queries import ListPassagesQuery
from bible_music.app.passage_planning.views import (
    ListPassagesView,
    SavedPassageView,
    SavedSongPassageView,
)
from bible_music.app.take_review.queries import BrowseTakesQuery
from bible_music.desktop_adapter.passage_planner import PassagePlanner
from bible_music.desktop_adapter.passages import PassagesWindow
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

pytestmark = [pytest.mark.component, pytest.mark.q2]

PLAN = SavedPassageView(
    "plan",
    "1",
    "edition",
    "Example 1:1–3",
    5,
    30,
    (SavedSongPassageView(5, 16, True), SavedSongPassageView(16, 30, False)),
)
EARLIER = SavedPassageView(
    "earlier",
    "2",
    "edition",
    "Example 2:1",
    35,
    42,
    (SavedSongPassageView(35, 42, False),),
)


class Workspace:
    def __init__(self) -> None:
        self.passages = (PLAN, EARLIER)
        self.browsed: list[BrowseTakesQuery] = []
        self.unavailable = False
        self.browse_finished: Callable[[], None] | None = None
        self.hold_browse = False
        self.review: TakeReviewWindow | None = None

    def list_passages(self, query: ListPassagesQuery) -> ListPassagesView:
        if self.unavailable:
            raise PassageStorageError("Could not read saved passage plans.")
        return ListPassagesView(self.passages)

    def open_review(self, query: BrowseTakesQuery) -> TakeReviewWindow:
        self.browsed.append(query)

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
            keepers_available=Mock(return_value=False),
        )
        self.review = TakeReviewWindow(
            TakeReviewPresenter(gateway, Mock(spec=AudioPlayback))
        )
        return self.review


@pytest.fixture
def workspace_screen(
    qt_app: QApplication,
) -> Iterator[tuple[PassagesWindow, Workspace]]:
    workspace = Workspace()
    planner = PassagePlanner(Mock(), Mock(), {"edition": "Example edition"}, str)
    screen = PassagesWindow(
        workspace.list_passages,
        workspace.open_review,
        planner,
        lambda edition: f"Label for {edition}",
        lambda range_: f"Range {range_.start}–{range_.stop}",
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
        "Example 1:1–3 · Label for edition\nKeepers selected · 1 of 2"
    )
    assert sources.item(1).text() == (
        "Example 2:1 · Label for edition\nKeepers selected · 0 of 1"
    )

    screen.findChild(QPushButton, "openSourcePassage").click()
    songs = screen.findChild(QListWidget, "songPassages")
    assert songs.currentRow() == 0
    assert songs.item(0).text() == "Song passage 1 · Range 5–16 · Keeper selected"
    songs.setCurrentRow(1)
    screen.findChild(QPushButton, "openSongPassage").click()
    (browse,) = workspace.browsed
    assert browse.song_passage == SongPassage(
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
    (browse,) = workspace.browsed
    assert browse.exclude_song_passages == frozenset(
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
            song_passages=(PLAN.song_passages[0], SavedSongPassageView(16, 30, True)),
        ),
    )
    assert workspace.review is not None
    workspace.review.close()
    assert qt_wait(lambda: songs.item(1).text().endswith("Keeper selected"))
    screen.findChild(QPushButton, "backToPassages").click()
    assert sources.item(1).text().endswith("Keepers selected · 2 of 2")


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
