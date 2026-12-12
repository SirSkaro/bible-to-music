import os
import subprocess
import sys
from pathlib import Path

import pytest

pytestmark = [pytest.mark.nfr, pytest.mark.q4]
ROOT = Path(__file__).resolve().parents[2]


def run_verify(
    *args: str, verbose: bool = True, log_directory: Path | None = None
) -> subprocess.CompletedProcess[str]:
    reporting = ("--verbose",) if verbose else ()
    temp_environment = {"TMPDIR": str(log_directory)} if log_directory else {}
    return subprocess.run(
        ["bash", "scripts/verify.sh", *reporting, *args],
        cwd=ROOT,
        env={
            **os.environ,
            **temp_environment,
            "PATH": os.pathsep.join(
                (str(Path(sys.executable).parent), os.environ["PATH"])
            ),
        },
        capture_output=True,
        text=True,
        check=False,
    )


def test_verification_summarizes_success_and_keeps_the_console_log(
    tmp_path: Path,
) -> None:
    result = run_verify(
        "--package", "main", "--scope", "unit", verbose=False, log_directory=tmp_path
    )

    assert result.returncode == 0, (result.stdout, result.stderr)
    (log,) = tmp_path.iterdir()
    assert result.stdout.splitlines() == [f"Verification passed. Log: {log}"]
    assert not result.stderr
    assert "test_desktop_entrypoint.py" in log.read_text(encoding="utf-8")


def test_package_scope_and_quadrant_narrow_the_test_run_together() -> None:
    result = run_verify(
        "--package", "storage_adapter", "--scope", "component", "--quadrant", "q1,q2"
    )

    assert result.returncode == 0, (result.stdout, result.stderr)
    assert "tests/component/storage_adapter/test_sqlite.py" in result.stdout
    assert "tests/unit/storage_adapter/test_take_reviews.py" not in result.stdout
    assert "tests/component/app/" not in result.stdout
    assert "confirmed kills" not in result.stdout


def test_acceptance_selects_the_desktop_scenarios_within_their_package() -> None:
    result = run_verify("--package", "main", "--acceptance")

    assert result.returncode == 0, (result.stdout, result.stderr)
    assert "tests/acceptance/main/test_take_review.py" in result.stdout
    assert "tests/unit/main/test_desktop_entrypoint.py" not in result.stdout


def test_package_alone_runs_its_unit_and_component_tests() -> None:
    result = run_verify("--package", "storage_adapter")

    assert result.returncode == 0, (result.stdout, result.stderr)
    assert "tests/unit/storage_adapter/test_take_reviews.py" in result.stdout
    assert "tests/component/storage_adapter/test_sqlite.py" in result.stdout
    assert "tests/component/app/" not in result.stdout


def test_architecture_runs_pytest_contracts_and_import_linter() -> None:
    result = run_verify("--nfr", "architecture")

    assert result.returncode == 0, (result.stdout, result.stderr)
    assert "tests/architecture/test_app_contracts.py" in result.stdout
    assert "Contracts:" in result.stdout
    assert "tests/unit" not in result.stdout
    assert "confirmed kills" not in result.stdout


def test_verification_preserves_a_failure_status_and_logs_the_diagnostic(
    tmp_path: Path,
) -> None:
    result = run_verify(
        "--package", "domain_typo", verbose=False, log_directory=tmp_path
    )

    assert result.returncode == 2
    (log,) = tmp_path.iterdir()
    assert not result.stdout
    assert result.stderr.splitlines() == [f"Verification failed (exit 2). Log: {log}"]
    assert "invalid choice: 'domain_typo'" in log.read_text(encoding="utf-8")
