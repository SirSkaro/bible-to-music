"""Run a mutant's full pytest suite and report the test that failed."""

from __future__ import annotations

import json
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    import pytest

PYTEST_STATUS = "PYTEST_EXIT="
KILLING_TEST = "PYTEST_KILLING_TEST="


class KillingTest:
    def __init__(self) -> None:
        self.nodeid: str | None = None

    def pytest_runtest_logreport(self, report: pytest.TestReport) -> None:
        if report.when == "call" and report.failed:
            self.nodeid = report.nodeid


def killing_test(output: str) -> str | None:
    lines = output.splitlines()
    if len(lines) < 2 or not lines[-2].startswith(KILLING_TEST):
        return None
    try:
        nodeid = json.loads(lines[-2].removeprefix(KILLING_TEST))
    except json.JSONDecodeError:
        return None
    return nodeid if isinstance(nodeid, str) else None


def main(args: list[str]) -> int:
    import pytest

    recording = KillingTest()
    status = pytest.main(args, plugins=[recording])
    if status == pytest.ExitCode.TESTS_FAILED and recording.nodeid:
        print(KILLING_TEST + json.dumps(recording.nodeid))
    print(f"{PYTEST_STATUS}{int(status)}")
    return int(status)
