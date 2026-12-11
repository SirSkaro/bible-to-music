"""Run pytest in a Cosmic Ray workspace, optionally trying a previous killing test."""

from __future__ import annotations

import hashlib
import json
import os
import subprocess
import sys
from collections.abc import Generator
from dataclasses import dataclass
from pathlib import Path

PYTEST_OPTIONS = ("-qx", "-p", "no:cacheprovider", "-m", "unit or component")
PYTEST_STATUS = "PYTEST_EXIT="
KILLING_TEST = "PYTEST_KILLING_TEST="
HISTORY_HIT = "PYTEST_HISTORY_HIT"
CANDIDATES_FILE = ".mutation-candidates.json"
FULL_TIMEOUT = 10
PROBE_TIMEOUT = 3


@dataclass
class TestEvidence:
    passing_test: str | None = None
    killing_test: str | None = None


def run_pytest(paths: list[str]) -> tuple[int, TestEvidence]:
    import pytest

    class EvidencePlugin:
        def __init__(self) -> None:
            self.evidence = TestEvidence()

        @pytest.hookimpl(wrapper=True)
        def pytest_runtest_makereport(
            self, item: pytest.Item, call: pytest.CallInfo[None]
        ) -> Generator[None, pytest.TestReport, pytest.TestReport]:
            report = yield
            if (
                report.when == "call"
                and report.passed
                and not hasattr(report, "wasxfail")
            ):
                self.evidence.passing_test = item.nodeid
            if report.when == "call" and report.failed and call.excinfo is not None:
                if call.excinfo.errisinstance(AssertionError):
                    self.evidence.killing_test = item.nodeid
            return report

    plugin = EvidencePlugin()
    status = pytest.main([*PYTEST_OPTIONS, *paths], plugins=[plugin])
    return int(status), plugin.evidence


def test_command(*args: str) -> list[str]:
    return [sys.executable, str(Path(__file__).resolve()), *args]


def probe(nodeid: str, *, clean: bool, workspace: Path, env: dict[str, str]) -> bool:
    expected = "pass" if clean else "fail"
    try:
        result = subprocess.run(
            [
                sys.executable,
                str(workspace / Path(__file__).name),
                "probe",
                expected,
                nodeid,
            ],
            cwd=workspace,
            env=env,
            capture_output=True,
            text=True,
            timeout=PROBE_TIMEOUT,
            check=False,
        )
    except subprocess.TimeoutExpired:
        return False
    return result.returncode == 0 and result.stdout.endswith("PYTEST_PROBE=confirmed\n")


def probe_result(expected: str, nodeid: str) -> int:
    status, evidence = run_pytest(["--", nodeid])
    confirmed = (expected, status) == ("pass", 0) and evidence.passing_test == nodeid
    confirmed |= (expected, status) == ("fail", 1) and evidence.killing_test == nodeid
    if confirmed:
        print("PYTEST_PROBE=confirmed")
    return 0 if confirmed else 1


def print_verdict(status: int, digest: str, nodeid: str | None) -> int:
    if status == 1 and nodeid:
        print(KILLING_TEST + json.dumps([digest, nodeid]))
    print(f"{PYTEST_STATUS}{status}")
    return status


def run_full(digest: str, paths: list[str]) -> int:
    status, evidence = run_pytest(paths)
    return print_verdict(status, digest, evidence.killing_test)


def try_history(digest: str, paths: list[str]) -> int:
    candidates = json.loads(Path(CANDIDATES_FILE).read_text(encoding="utf-8"))
    if (nodeid := candidates.get(digest)) and probe(
        nodeid, clean=False, workspace=Path.cwd(), env=dict(os.environ)
    ):
        print(HISTORY_HIT)
        return print_verdict(1, digest, nodeid)

    # The fallback gets the original timeout and a fresh Python process.
    try:
        return subprocess.run(
            test_command("full", digest, *paths), timeout=FULL_TIMEOUT, check=False
        ).returncode
    except subprocess.TimeoutExpired:
        return 1  # No pytest verdict marker. The gate treats this as incomplete.


def main() -> int:
    mode, subject, *paths = sys.argv[1:]
    if mode == "probe":
        return probe_result(subject, paths[0])
    if mode == "full":
        return run_full(subject, paths)
    digest = hashlib.sha256(Path(subject).read_bytes()).hexdigest()
    if mode == "history":
        return try_history(digest, paths)
    return run_full(digest, paths)


if __name__ == "__main__":
    raise SystemExit(main())
