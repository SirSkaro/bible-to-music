import os
import subprocess
import sys
from pathlib import Path

import pytest

pytestmark = [pytest.mark.nfr, pytest.mark.q4]
ROOT = Path(__file__).resolve().parents[2]


def run_verify(*args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        ["bash", "scripts/verify.sh", *args],
        cwd=ROOT,
        env={
            **os.environ,
            "PATH": os.pathsep.join(
                (str(Path(sys.executable).parent), os.environ["PATH"])
            ),
        },
        capture_output=True,
        text=True,
        check=False,
    )


def test_package_scope_and_quadrant_narrow_the_test_run_together() -> None:
    result = run_verify(
        "--package", "storage_adapter", "--scope", "component", "--quadrant", "q1,q2"
    )

    assert result.returncode == 0, (result.stdout, result.stderr)
    assert "tests/component/storage_adapter/test_sqlite.py" in result.stdout
    assert "tests/unit/storage_adapter/test_take_reviews.py" not in result.stdout
    assert "tests/component/app/" not in result.stdout
    assert "confirmed kills" not in result.stdout


def test_acceptance_selects_the_desktop_scenario_within_its_package() -> None:
    result = run_verify(
        "--package", "main", "--scope", "functional", "--quadrant", "q2", "--acceptance"
    )

    assert result.returncode == 0, (result.stdout, result.stderr)
    assert "tests/acceptance/main/test_reopen_take_review.py" in result.stdout
    assert "tests/functional/main/test_offline_take_review.py" not in result.stdout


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


def test_unknown_package_fails_with_a_usage_error() -> None:
    result = run_verify("--package", "domain_typo")

    assert result.returncode == 2
    assert "domain_typo" in result.stderr
