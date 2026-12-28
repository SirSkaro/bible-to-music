"""A workspace alarm can service a second purchase during a slow transfer."""

from collections.abc import Callable, Iterator
from contextlib import contextmanager
from threading import Event
from unittest.mock import Mock

import pytest
from PySide6.QtCore import QThread, QTimer

from bible_music.app.generation.commands import RecoverDueGenerationCommand
from bible_music.app.generation.queries import RecoveryScheduleQuery
from bible_music.app.generation.views import (
    DueGenerationView,
    GenerationProgressView,
    RecoveryCheckView,
    RecoveryScheduleView,
)
from bible_music.app.production_runs.errors import ProductionRunStorageError
from bible_music.desktop_adapter.workspace_recovery import WorkspaceRecovery

pytestmark = [pytest.mark.component, pytest.mark.q1]
type Wait = Callable[[Callable[[], bool]], bool]

FIRST = DueGenerationView("run", "one")
SECOND = DueGenerationView("next", "one")
THIRD = DueGenerationView("run", "three")
IDLE = RecoveryScheduleView((), None)


class Studio:
    def __init__(self, wait: Wait) -> None:
        self.wait = wait
        self.changes: list[GenerationProgressView] = []
        self.problems: list[str] = []
        self.closed: list[bool] = []
        self.timer = QTimer()
        self.now = 100.0
        self.schedule = Mock(return_value=IDLE)
        self.check = Mock()
        self.workspace = WorkspaceRecovery(
            self.schedule, self.check, lambda: self.now, self.timer
        )
        self.workspace.updates.subscribe(self.changes.append)
        self.workspace.problem.connect(self.problems.append)
        self.workspace.drained.connect(lambda: self.closed.append(True))

    def close(self) -> None:
        if not self.workspace.request_close():
            assert self.wait(lambda: bool(self.closed))

    @contextmanager
    def hold(self) -> Iterator[tuple[Event, Event]]:
        started = Event()
        released = Event()
        try:
            yield started, released
        finally:
            released.set()


@pytest.fixture
def studio(qt_wait: Wait) -> Iterator[Studio]:
    studio = Studio(qt_wait)
    try:
        yield studio
    finally:
        studio.close()


def test_two_slow_operations_leave_the_next_purchase_queued_until_a_slot_opens(
    studio: Studio,
) -> None:
    waiting = [FIRST, SECOND, THIRD]
    checks: list[DueGenerationView] = []
    studio.schedule.side_effect = lambda query: RecoveryScheduleView(
        tuple(waiting), None
    )

    with studio.hold() as (first, release), studio.hold() as (second, finish):

        def check(command: RecoverDueGenerationCommand) -> RecoveryCheckView:
            assert not QThread.isMainThread()
            key = DueGenerationView(command.run_id, command.operation_id)
            checks.append(key)
            if key == FIRST:
                first.set()
                assert release.wait(5)
            elif key == SECOND:
                second.set()
                assert finish.wait(5)
            waiting.remove(key)
            return RecoveryCheckView(Mock(operation_id=command.operation_id))

        studio.check.side_effect = check
        studio.workspace.wake()
        assert studio.wait(lambda: first.is_set() and second.is_set())
        assert set(checks) == {FIRST, SECOND}
        finish.set()
        assert studio.wait(lambda: len(studio.changes) == 2)
        assert [change.operation_id for change in studio.changes] == ["one", "three"]
        assert len(checks) == 3
        assert not studio.workspace.request_close()
        assert not studio.closed
    assert studio.wait(lambda: bool(studio.closed))
    assert not studio.timer.isActive()
    assert len(studio.changes) == 2 and not studio.problems


def test_a_local_failure_does_not_spin_or_prevent_recovery_of_other_jobs(
    studio: Studio,
) -> None:
    studio.schedule.side_effect = [
        RecoveryScheduleView((FIRST,), None),
        RecoveryScheduleView((FIRST, SECOND), None),
        RecoveryScheduleView((FIRST,), None),
    ]
    studio.check.side_effect = [
        ProductionRunStorageError("Could not commit."),
        RecoveryCheckView(Mock(operation_id="other")),
    ]
    studio.workspace.wake()
    assert studio.wait(lambda: studio.schedule.call_count >= 3)
    studio.close()
    assert studio.problems == ["Could not commit."]
    assert [view.operation_id for view in studio.changes] == ["other"]
    assert [call.args[0].run_id for call in studio.check.call_args_list] == [
        "run",
        "next",
    ]


@pytest.mark.parametrize(
    ("deadline", "delay"), [(107_001, 7001), (99_999, 0), (10**14, 2_147_483_647)]
)
def test_alarm_uses_the_deadline_remaining_at_delivery_and_stops_on_close(
    studio: Studio, deadline: int, delay: int
) -> None:
    studio.schedule.side_effect = [RecoveryScheduleView((), deadline), IDLE]
    studio.workspace.wake()
    assert studio.timer.isSingleShot() and studio.timer.interval() == 0
    if delay:
        assert studio.wait(lambda: studio.timer.interval() == delay)
        assert studio.timer.isActive()
    else:
        assert studio.wait(lambda: studio.schedule.call_count == 2)
        assert studio.timer.interval() == 0
    studio.close()
    studio.workspace.wake()
    assert not studio.timer.isActive()
    assert not studio.workspace.begin_manual(("run", "one"))
    studio.check.assert_not_called()


def test_an_intervening_submission_invalidates_a_slow_schedule_read(
    studio: Studio,
) -> None:
    with studio.hold() as (started, release):

        def schedule(query: RecoveryScheduleQuery) -> RecoveryScheduleView:
            assert query == RecoveryScheduleQuery() and not QThread.isMainThread()
            if not started.is_set():
                started.set()
                assert release.wait(5)
                return RecoveryScheduleView((FIRST,), None)
            return RecoveryScheduleView((), 105_000)

        studio.schedule.side_effect = schedule
        studio.workspace.wake()
        assert studio.wait(started.is_set)
        studio.workspace.wake()
        assert not studio.timer.isActive()
    assert studio.wait(lambda: studio.timer.interval() == 5000)
    studio.check.assert_not_called()


def test_close_during_discovery_prevents_dispatch_and_waits_for_the_read(
    studio: Studio,
) -> None:
    with studio.hold() as (started, release):

        def schedule(query: RecoveryScheduleQuery) -> RecoveryScheduleView:
            started.set()
            assert release.wait(5)
            return RecoveryScheduleView((FIRST,), 130_000)

        studio.schedule.side_effect = schedule
        studio.workspace.wake()
        assert studio.wait(started.is_set)
        assert not studio.workspace.request_close()
        assert not studio.closed
    assert studio.wait(lambda: bool(studio.closed))
    studio.check.assert_not_called()
    assert not studio.timer.isActive()


def test_a_manual_check_occupies_only_its_own_request_until_completion(
    studio: Studio,
) -> None:
    studio.schedule.side_effect = [
        RecoveryScheduleView((FIRST, SECOND), None),
        RecoveryScheduleView((FIRST,), 200_000),
        RecoveryScheduleView((FIRST,), None),
        IDLE,
    ]
    studio.check.return_value = RecoveryCheckView(None)
    assert studio.workspace.begin_manual(("run", "one"))
    studio.workspace.wake()
    assert studio.wait(lambda: studio.timer.interval() == 100_000)
    studio.check.assert_called_once_with(RecoverDueGenerationCommand("next", "one"))
    studio.workspace.end_manual()
    assert studio.wait(lambda: studio.schedule.call_count == 4)
    assert studio.check.call_args.args == (RecoverDueGenerationCommand("run", "one"),)
    assert not studio.changes and not studio.problems


def test_read_failure_waits_for_another_wakeup(studio: Studio) -> None:
    studio.schedule.side_effect = ProductionRunStorageError("Cannot open workspace.")
    studio.workspace.wake()
    assert studio.wait(lambda: bool(studio.problems))
    assert studio.problems == ["Cannot open workspace."]
    assert not studio.timer.isActive()
    studio.check.assert_not_called()


def test_close_waits_for_both_background_transfers(studio: Studio) -> None:
    studio.schedule.return_value = RecoveryScheduleView((FIRST, SECOND), None)
    second = Event()
    with studio.hold() as (first, release):

        def check(command: RecoverDueGenerationCommand) -> RecoveryCheckView:
            (first if command.run_id == "run" else second).set()
            assert release.wait(5)
            return RecoveryCheckView(None)

        studio.check.side_effect = check
        studio.workspace.wake()
        assert studio.wait(lambda: first.is_set() and second.is_set())
        assert not studio.workspace.begin_manual(("run", "one"))
        assert not studio.workspace.request_close()
    assert studio.wait(studio.workspace.request_close)
    assert studio.closed == [True]
    assert not studio.changes and not studio.problems


def test_a_completed_transfer_invalidates_a_concurrent_schedule_read(
    studio: Studio,
) -> None:
    with studio.hold() as (started, finish), studio.hold() as (reading, deliver):

        def check(command: RecoverDueGenerationCommand) -> RecoveryCheckView:
            started.set()
            assert finish.wait(5)
            return RecoveryCheckView(Mock(operation_id="one"))

        def schedule(query: RecoveryScheduleQuery) -> RecoveryScheduleView:
            if not started.is_set():
                return RecoveryScheduleView((FIRST,), None)
            if not reading.is_set():
                reading.set()
                assert deliver.wait(5)
                return RecoveryScheduleView((), 150_000)
            return RecoveryScheduleView((), 107_000)

        studio.check.side_effect = check
        studio.schedule.side_effect = schedule
        studio.workspace.wake()
        assert studio.wait(started.is_set)
        studio.workspace.wake()
        assert studio.wait(reading.is_set)
        finish.set()
        assert studio.wait(lambda: bool(studio.changes))
    assert studio.wait(lambda: studio.timer.interval() == 7000)
    studio.check.assert_called_once_with(RecoverDueGenerationCommand("run", "one"))
