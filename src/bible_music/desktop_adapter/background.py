"""Run desktop operations on a worker and return results to the GUI thread."""

import logging
from collections.abc import Callable
from functools import partial
from typing import Optional

from PySide6.QtCore import QObject, Qt, QThread

_LOG = logging.getLogger(__name__)


class _BackgroundTask(QThread):
    def __init__(self, work: Callable[[], Callable[[], None]], parent: QObject) -> None:
        super().__init__(parent)
        self._work = work
        self._deliver: Callable[[], None]

    def run(self) -> None:
        self._deliver = self._work()

    def take_delivery(self) -> Callable[[], None]:
        deliver = self._deliver
        del self._deliver
        del self._work
        return deliver


class BackgroundGateway(QObject):
    """Each presenter submits one operation at a time."""

    def __init__(
        self, expected_errors: tuple[type[Exception], ...], failure_message: str
    ) -> None:
        super().__init__()
        self._expected_errors = expected_errors
        self._failure_message = failure_message
        self._task: Optional[_BackgroundTask] = None

    def _perform[Result](
        self,
        operation: Callable[[], Result],
        on_success: Callable[[Result], None],
        on_error: Callable[[str], None],
    ) -> None:
        def work() -> Callable[[], None]:
            try:
                return partial(on_success, operation())
            except self._expected_errors as error:
                return partial(on_error, str(error))
            except Exception:
                _LOG.exception(self._failure_message)
                return partial(on_error, self._failure_message)

        self._task = _BackgroundTask(work, self)
        self._task.finished.connect(
            self._finish_task, Qt.ConnectionType.QueuedConnection
        )
        self._task.start()

    def _finish_task(self) -> None:
        task = self._task
        self._task = None
        if task:
            # The queued signal can arrive before Qt has released the native thread.
            task.wait()
            deliver = task.take_delivery()
            task.deleteLater()
            deliver()
