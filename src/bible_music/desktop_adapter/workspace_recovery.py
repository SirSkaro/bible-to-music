"""Drive synchronous recovery steps without occupying the arrangement editor."""

from collections.abc import Callable
from functools import partial
from math import floor

from PySide6.QtCore import QTimer, Signal
from reactivex import Observable
from reactivex.subject import Subject

from bible_music.app.generation.commands import RecoverDueGenerationCommand
from bible_music.app.generation.ports.inbound import (
    GetRecoverySchedulePort,
    RecoverDueGenerationPort,
)
from bible_music.app.generation.queries import RecoveryScheduleQuery
from bible_music.app.generation.views import (
    GenerationProgressView,
    RecoveryCheckView,
    RecoveryScheduleView,
)
from bible_music.app.production_runs.errors import ProductionRunStorageError

from .background import BackgroundGateway

type _Key = tuple[str, str]


class _Check(BackgroundGateway):
    def __init__(self) -> None:
        super().__init__((ProductionRunStorageError,), "Generation recovery failed.")

    def start(
        self,
        work: Callable[[], RecoveryCheckView],
        done: Callable[[RecoveryCheckView], None],
        failed: Callable[[str], None],
    ) -> None:
        self._perform(work, done, failed)


class WorkspaceRecovery(BackgroundGateway):
    """One alarm per workspace. Keep each operation occupied through registration."""

    drained = Signal()
    problem = Signal(str)

    def __init__(
        self,
        schedule: GetRecoverySchedulePort,
        check: RecoverDueGenerationPort,
        now: Callable[[], float],
        timer: QTimer,
    ) -> None:
        super().__init__(
            (ProductionRunStorageError,), "Could not read the recovery schedule."
        )
        self._schedule = schedule
        self._check = check
        self._now = now
        self._timer = timer
        timer.setSingleShot(True)
        timer.timeout.connect(self._read)
        self._reading = False
        self._again = False
        self._closing = False
        self._blocked: set[_Key] = set()
        self._manual: _Key | None = None
        self._active: dict[_Key, _Check] = {}
        self._updates = Subject[GenerationProgressView]()

    @property
    def updates(self) -> Observable[GenerationProgressView]:
        return self._updates

    def begin_manual(self, key: _Key) -> bool:
        if key in self._active or self._closing:
            return False
        self._blocked.discard(key)
        self._manual = key
        return True

    def end_manual(self) -> None:
        self._manual = None
        self.wake()

    def wake(self) -> None:
        if self._closing:
            return
        if self._reading:
            self._again = True
        else:
            self._timer.start(0)

    def _read(self) -> None:
        self._reading = True
        self._perform(
            partial(self._schedule, RecoveryScheduleQuery()),
            self._dispatch,
            self._failed,
        )

    def _failed(self, reason: str) -> None:
        self.problem.emit(reason)
        self._dispatch(RecoveryScheduleView((), None))

    def _dispatch(self, schedule: RecoveryScheduleView) -> None:
        self._reading = False
        if self._closing:
            self._drain()
            return
        if self._again:
            self._again = False
            self._read()
            return
        for due in schedule.due:
            if len(self._active) == 2:
                return
            key = due.run_id, due.operation_id
            if key in self._active or key == self._manual or key in self._blocked:
                continue
            worker = _Check()
            self._active[key] = worker
            worker.start(
                partial(self._check, RecoverDueGenerationCommand(*key)),
                partial(self._finished, key),
                partial(self._error, key),
            )
        if schedule.wake_at_ms is not None:
            delay = schedule.wake_at_ms - floor(self._now() * 1000)
            self._timer.start(max(0, min(delay, 2_147_483_647)))

    def _error(self, key: _Key, reason: str) -> None:
        self._blocked.add(key)
        self.problem.emit(reason)
        self._finished(key, RecoveryCheckView(None))

    def _finished(self, key: _Key, result: RecoveryCheckView) -> None:
        self._active.pop(key).deleteLater()
        if self._closing:
            self._drain()
            return
        if result.progress is not None:
            self._updates.on_next(result.progress)
        if self._reading:
            self._again = True
        else:
            self._timer.stop()
            self._read()

    def request_close(self) -> bool:
        self._closing = True
        self._timer.stop()
        return not self._reading and not self._active

    def _drain(self) -> None:
        if not self._reading and not self._active:
            self.drained.emit()
