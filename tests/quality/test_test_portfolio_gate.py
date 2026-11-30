import shutil
import subprocess
import sys
from pathlib import Path

import pytest

pytestmark = [pytest.mark.nfr, pytest.mark.q4]

THRESHOLDS = """\
minimum-unit-percent = 70
maximum-component-percent = 25
maximum-functional-percent = 5
"""


@pytest.fixture
def portfolio(tmp_path: Path) -> Path:
    project = Path(__file__).resolve().parents[2]
    scripts = tmp_path / "scripts/_verification"
    scripts.mkdir(parents=True)
    for filename in ("__init__.py", "__main__.py", "portfolio.py", "config.py"):
        shutil.copy2(project / "scripts/_verification" / filename, scripts)
    tests = tmp_path / "tests"
    tests.mkdir()
    shutil.copy2(project / "tests/conftest.py", tests)
    (tmp_path / "pyproject.toml").write_text(
        """\
[tool.pytest.ini_options]
addopts = ["--strict-markers"]
markers = ["unit", "component", "functional", "nfr", "q1", "q2", "q3", "q4"]

[tool.bible-music.verification.test-portfolio]
"""
        + THRESHOLDS,
        encoding="utf-8",
    )
    write_cases(tmp_path, "unit", "q2", 14)
    write_cases(tmp_path, "component", "q1", 5)
    write_cases(tmp_path, "functional", "q2", 1)
    write_cases(tmp_path, "nfr", "q4", 3)
    return tmp_path


def write_cases(root: Path, scope: str, quadrant: str, count: int) -> None:
    (root / "tests" / f"test_{scope}.py").write_text(
        f"""\
import pytest

pytestmark = [pytest.mark.{scope}, pytest.mark.{quadrant}]

@pytest.mark.parametrize("case", range({count}))
def test_example(case: int) -> None:
    raise AssertionError("The portfolio check only collects tests")
""",
        encoding="utf-8",
    )


def run_portfolio(root: Path) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, "-m", "scripts._verification", "--nfr", "portfolio"],
        cwd=root,
        capture_output=True,
        text=True,
        check=False,
    )


def test_portfolio_counts_parametrized_behavior_cases_at_the_thresholds(
    portfolio: Path,
) -> None:
    result = run_portfolio(portfolio)

    assert result.returncode == 0, (result.stdout, result.stderr)
    assert "unit: 14/20 (70.0%)" in result.stdout
    assert "component: 5/20 (25.0%)" in result.stdout
    assert "functional: 1/20 (5.0%)" in result.stdout


@pytest.mark.parametrize(
    ("setting", "scope"),
    [
        ("minimum-unit", "unit"),
        ("maximum-component", "component"),
        ("maximum-functional", "functional"),
    ],
)
def test_each_threshold_can_independently_fail_the_gate(
    portfolio: Path, setting: str, scope: str
) -> None:
    stricter = {
        "minimum-unit": ("70", "71"),
        "maximum-component": ("25", "24"),
        "maximum-functional": ("5", "4"),
    }
    current, replacement = stricter[setting]
    config = portfolio / "pyproject.toml"
    config.write_text(
        config.read_text(encoding="utf-8").replace(
            f"{setting}-percent = {current}", f"{setting}-percent = {replacement}"
        ),
        encoding="utf-8",
    )

    result = run_portfolio(portfolio)

    assert result.returncode == 1, (result.stdout, result.stderr)
    (failure,) = [line for line in result.stdout.splitlines() if "[FAIL]" in line]
    assert failure.strip().startswith(f"{scope}:")


@pytest.mark.parametrize(
    "markers",
    [
        "",
        "@pytest.mark.unit",
        "@pytest.mark.q4",
        "@pytest.mark.unit\n@pytest.mark.component\n@pytest.mark.q2",
    ],
)
def test_unclassified_or_ambiguous_cases_fail_collection(
    portfolio: Path, markers: str
) -> None:
    (portfolio / "tests/test_misclassified.py").write_text(
        f"import pytest\n{markers}\ndef test_example() -> None:\n    pass\n",
        encoding="utf-8",
    )

    result = run_portfolio(portfolio)

    assert result.returncode != 0
    assert "test_misclassified.py::test_example" in result.stderr
    assert "needs one execution group and one quadrant marker" in result.stderr


def test_portfolio_rejects_a_suite_with_only_nfr_cases(portfolio: Path) -> None:
    for scope in ("unit", "component", "functional"):
        (portfolio / "tests" / f"test_{scope}.py").unlink()

    result = run_portfolio(portfolio)

    assert result.returncode == 1
    assert "no behavioral cases collected" in result.stdout


def test_portfolio_rejects_an_invalid_threshold(portfolio: Path) -> None:
    config = portfolio / "pyproject.toml"
    config.write_text(
        config.read_text(encoding="utf-8").replace(
            "maximum-functional-percent = 5", "maximum-functional-percent = 101"
        ),
        encoding="utf-8",
    )

    result = run_portfolio(portfolio)

    assert result.returncode == 2
    assert "test-portfolio.maximum-functional-percent" in result.stderr


def test_portfolio_checks_all_scopes_when_pytest_defaults_select_unit_tests(
    portfolio: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("PYTEST_ADDOPTS", "-m unit")

    result = run_portfolio(portfolio)

    assert result.returncode == 0, (result.stdout, result.stderr)
    assert "component: 5/20" in result.stdout
    assert "functional: 1/20" in result.stdout


def test_portfolio_rejects_partial_collection_from_project_config(
    portfolio: Path,
) -> None:
    config = portfolio / "pyproject.toml"
    config.write_text(
        config.read_text(encoding="utf-8").replace(
            'addopts = ["--strict-markers"]',
            'addopts = ["--strict-markers", "-m", "unit"]',
        ),
        encoding="utf-8",
    )

    result = run_portfolio(portfolio)

    assert result.returncode != 0
    assert "requires the full suite" in result.stderr
