from __future__ import annotations

from collections.abc import Callable
from time import monotonic
from typing import TYPE_CHECKING

import pytest

if TYPE_CHECKING:
    from PySide6.QtWidgets import QApplication

GROUPS = {"unit", "component", "functional", "nfr"}
QUADRANTS = {"q1", "q2", "q3", "q4"}


@pytest.fixture(scope="session")
def qt_app() -> QApplication:
    from PySide6.QtWidgets import QApplication

    return QApplication(["bible-music", "-platform", "offscreen"])


@pytest.fixture
def qt_wait(qt_app: QApplication) -> Callable[[Callable[[], bool]], bool]:
    from PySide6.QtTest import QTest

    def wait_until(condition: Callable[[], bool]) -> bool:
        deadline = monotonic() + 2
        while not condition():
            if monotonic() >= deadline:
                return False
            QTest.qWait(5)
        return True

    return wait_until


@pytest.hookimpl(tryfirst=True)
def pytest_collection_modifyitems(items: list[pytest.Item]) -> None:
    for item in items:
        markers = {mark.name for mark in item.iter_markers()}
        if len(markers & GROUPS) != 1 or len(markers & QUADRANTS) != 1:
            raise pytest.UsageError(
                f"{item.nodeid} needs one execution group and one quadrant marker."
            )
