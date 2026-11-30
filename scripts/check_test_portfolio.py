"""Check the scope distribution of the full pytest behavioral suite."""

import argparse
import os
from collections import Counter
from pathlib import Path

import pytest
from verification_config import PortfolioThresholds, load_portfolio_thresholds

ROOT = Path(__file__).resolve().parents[1]
BEHAVIORAL_SCOPES = ("unit", "component", "functional")


class PortfolioCollection:
    def __init__(self) -> None:
        self.counts: Counter[str] = Counter()

    def pytest_deselected(self, items: list[pytest.Item]) -> None:
        raise pytest.UsageError(
            f"The test portfolio requires the full suite ({len(items)} cases deselected)."
        )

    def pytest_collection_finish(self, session: pytest.Session) -> None:
        self.counts.update(
            scope
            for item in session.items
            for scope in BEHAVIORAL_SCOPES
            if item.get_closest_marker(scope) is not None
        )


def report_portfolio(counts: Counter[str], thresholds: PortfolioThresholds) -> int:
    total = counts.total()
    if total == 0:
        print("Test portfolio failed: no behavioral cases collected.")
        return 1

    bounds = (
        ("unit", "minimum", thresholds.minimum_unit_percent),
        ("component", "maximum", thresholds.maximum_component_percent),
        ("functional", "maximum", thresholds.maximum_functional_percent),
    )
    status = 0
    print("Behavioral test portfolio:")
    for scope, bound, threshold in bounds:
        count = counts[scope]
        actual = 100 * count
        limit = threshold * total
        passes = actual >= limit if bound == "minimum" else actual <= limit
        result = "PASS" if passes else "FAIL"
        print(
            f"  {scope}: {count}/{total} ({count / total:.1%}), "
            f"{bound} {threshold}% [{result}]"
        )
        if not passes:
            status = 1
    return status


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.parse_args()
    try:
        thresholds = load_portfolio_thresholds(ROOT)
    except (KeyError, ValueError) as error:
        parser.error(str(error))

    # The portfolio always covers the repository, including during focused runs.
    os.environ.pop("PYTEST_ADDOPTS", None)
    collection = PortfolioCollection()
    status = pytest.main(
        [
            "-c",
            str(ROOT / "pyproject.toml"),
            "--collect-only",
            "--disable-plugin-autoload",
            "-qq",
            "-p",
            "no:cacheprovider",
            str(ROOT / "tests"),
        ],
        plugins=[collection],
    )
    return status or report_portfolio(collection.counts, thresholds)


if __name__ == "__main__":
    raise SystemExit(main())
