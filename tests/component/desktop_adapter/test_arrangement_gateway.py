from collections.abc import Callable
from unittest.mock import Mock

import pytest
from PySide6.QtCore import QThread

from bible_music.app.arranging.commands import ApproveArrangementCommand
from bible_music.app.arranging.errors import ArrangementStorageError
from bible_music.app.arranging.queries import LatestArrangementQuery
from bible_music.app.arranging.views import LatestArrangementView
from bible_music.desktop_adapter.arrangement_gateway import QtArrangementGateway
from bible_music.desktop_adapter.arrangement_presenter import (
    Arrangement,
    Brief,
    Direction,
)
from bible_music.domain.scripture import (
    PassagePlanRevision,
    ScriptureRange,
    SongPassage,
)

pytestmark = [pytest.mark.component, pytest.mark.q1]

SONG = SongPassage(PassagePlanRevision("plan", "2"), ScriptureRange("edition", 4, 8))


def test_latest_reads_the_selected_song_off_thread_and_delivers_on_the_gui_thread(
    qt_wait: Callable[[Callable[[], bool]], bool],
) -> None:
    lookups: list[tuple[bool, LatestArrangementQuery]] = []
    results: list[tuple[bool, Arrangement | None]] = []
    errors: list[str] = []

    def latest(query: LatestArrangementQuery) -> LatestArrangementView:
        lookups.append((QThread.isMainThread(), query))
        return LatestArrangementView(None)

    gateway = QtArrangementGateway(Mock(), Mock(), latest, Mock(), Mock(), Mock())
    gateway.latest(
        SONG,
        lambda result: results.append((QThread.isMainThread(), result)),
        errors.append,
    )
    assert qt_wait(lambda: bool(results or errors))
    assert not errors
    assert lookups == [(False, LatestArrangementQuery(SONG))]
    assert results == [(True, None)]


def test_preview_rejects_conflicting_directions_before_it_calls_the_artist(
    qt_wait: Callable[[Callable[[], bool]], bool],
) -> None:
    preview = Mock()
    gateway = QtArrangementGateway(preview, Mock(), Mock(), Mock(), Mock(), Mock())
    errors: list[str] = []
    brief = Brief(
        Direction("Delegated"),
        Direction("Fixed", "Jazz"),
        Direction("Fixed", "Genre: Folk\nQuiet"),
        "Balanced",
        "",
    )
    gateway.preview(SONG, brief, Mock(), errors.append)
    assert qt_wait(lambda: bool(errors))
    assert "Jazz" in errors[0] and "Folk" in errors[0]
    preview.assert_not_called()


def test_approval_reports_storage_failure_for_the_displayed_proposal(
    qt_wait: Callable[[Callable[[], bool]], bool],
) -> None:
    approve = Mock(side_effect=ArrangementStorageError("Could not save."))
    gateway = QtArrangementGateway(Mock(), approve, Mock(), Mock(), Mock(), Mock())
    errors: list[str] = []
    gateway.approve(SONG, "fifth", Mock(), errors.append)
    assert qt_wait(lambda: bool(errors))
    approve.assert_called_once_with(ApproveArrangementCommand(SONG, "fifth"))
    assert errors == ["Could not save."]


def test_manual_resume_joins_the_workspace_exclusion_until_the_worker_finishes(
    qt_wait: Callable[[Callable[[], bool]], bool],
) -> None:
    recovery = Mock()
    recovery.begin_manual.side_effect = [False, True]
    resume = Mock(side_effect=ValueError("Failed lookup"))
    gateway = QtArrangementGateway(
        Mock(), Mock(), Mock(), Mock(), Mock(), resume, recovery
    )
    errors: list[str] = []
    gateway.resume("run", "one", Mock(), errors.append)
    assert errors == ["Already recovering this request."]
    resume.assert_not_called()
    recovery.end_manual.assert_not_called()
    gateway.resume("run", "two", Mock(), errors.append)
    assert qt_wait(lambda: len(errors) == 2)
    assert errors[1] == "Failed lookup"
    recovery.begin_manual.assert_called_with(("run", "two"))
    recovery.end_manual.assert_called_once_with()
