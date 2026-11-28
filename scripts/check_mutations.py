"""Gate each module's confirmed kills in a fresh Cosmic Ray session."""

import argparse
import json
import os
import shlex
import shutil
import subprocess
import sys
from collections import Counter, defaultdict
from collections.abc import Callable, Set
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import TypedDict

from verification_config import (
    SOURCE_PACKAGE,
    VerificationSettings,
    load_verification_settings,
    mutation_modules,
)


class MutationResult(TypedDict):
    worker_outcome: str
    test_outcome: str
    output: str | None


ROOT = Path(__file__).resolve().parents[1]
# Cosmic Ray 8.9.0 generates no mutants for these lookups and declarations.
MAY_HAVE_NO_MUTANTS = frozenset(
    {
        SOURCE_PACKAGE / "passage_planning/adapters/in_memory.py",
        SOURCE_PACKAGE / "passage_planning/app/ports/inbound.py",
        SOURCE_PACKAGE / "passage_planning/app/ports/outbound.py",
        SOURCE_PACKAGE / "take_review/adapters/in_memory.py",
        SOURCE_PACKAGE / "take_review/app/errors.py",
        SOURCE_PACKAGE / "take_review/app/ports/inbound.py",
        SOURCE_PACKAGE / "take_review/app/ports/outbound.py",
    }
)
PYTEST_STATUS = "PYTEST_EXIT="
MUTATION_TESTS = (
    "tests/domain",
    "tests/passage_planning",
    "tests/storage",
    "tests/take_review",
    "tests/architecture",
)
PYTEST_ARGS = ["-qx", "-p", "no:cacheprovider", *MUTATION_TESTS]


def pytest_status(result: MutationResult | None) -> str:
    if result is None:
        return "incomplete"
    if result["worker_outcome"] in {"no-test", "skipped"}:
        return "untested"
    if result["worker_outcome"] != "normal":
        return "incomplete"

    lines = (result["output"] or "").splitlines()
    marker = lines[-1] if lines else ""
    match (result["test_outcome"], marker):
        case ("killed", code) if code == f"{PYTEST_STATUS}1":
            return "killed"
        case ("survived", code) if code == f"{PYTEST_STATUS}0":
            return "survived"
        case (_, code) if code == f"{PYTEST_STATUS}5":
            return "untested"
        case _:
            return "incomplete"


def score_report(
    report: str,
    expected_modules: Set[Path],
    may_have_no_mutants: Set[Path] = frozenset(),
    *,
    minimum_for: Callable[[Path], int],
) -> bool:
    counts = defaultdict(Counter)
    for line in report.splitlines():
        job, result = json.loads(line)
        (mutation,) = job["mutations"]
        module = Path(mutation["module_path"])
        status = pytest_status(result)
        counts[module][status] += 1
        if status != "killed":
            print(
                f"{module}:{mutation['start_pos'][0]} {mutation['operator_name']} {status}"
            )

    absent = expected_modules - counts.keys()
    for module in sorted(absent & may_have_no_mutants):
        print(f"{module}: no mutants generated")
    missing = absent - may_have_no_mutants
    for module in sorted(missing):
        print(f"{module}: no mutation results")

    passed = not missing
    for module, outcomes in sorted(counts.items()):
        total = outcomes.total()
        killed = outcomes["killed"]
        floor = minimum_for(module)
        print(
            f"{module}: {killed}/{total} confirmed kills ({killed / total:.1%}, "
            f"minimum {floor}%)"
        )
        if outcomes["incomplete"] or 100 * killed < floor * total:
            passed = False
    return passed


def run_mutations(
    scope: Path,
    expected_modules: Set[Path],
    workspace: Path,
    settings: VerificationSettings,
) -> bool:
    shutil.copytree(
        ROOT / "src", workspace / "src", ignore=shutil.ignore_patterns("__pycache__")
    )
    for tests in MUTATION_TESTS:
        shutil.copytree(
            ROOT / tests,
            workspace / tests,
            ignore=shutil.ignore_patterns("__pycache__"),
        )
    shutil.copy2(ROOT / "pyproject.toml", workspace)
    env = {
        **os.environ,
        "PYTHONPATH": str(workspace / "src"),
        "PYTEST_DISABLE_PLUGIN_AUTOLOAD": "1",
    }
    subprocess.run(
        [sys.executable, "-m", "pytest", *PYTEST_ARGS],
        cwd=workspace,
        env=env,
        check=True,
    )

    # Cosmic Ray calls any nonzero status or timeout a kill. Record pytest's actual verdict.
    test_code = (
        f"import pytest; status = pytest.main({PYTEST_ARGS!r}); "
        f"print({PYTEST_STATUS!r} + str(int(status))); raise SystemExit(status)"
    )
    test_command = shlex.join((sys.executable, "-c", test_code))
    config = workspace / "mutation.toml"
    config.write_text(
        "[cosmic-ray]\n"
        f"module-path = {json.dumps(scope.as_posix())}\n"
        f"test-command = {json.dumps(test_command, ensure_ascii=False)}\n"
        "timeout = 10.0\n"
        "[cosmic-ray.distributor]\n"
        'name = "local"\n',
        encoding="utf-8",
    )
    session = "session.sqlite"
    cosmic_ray = shutil.which("cosmic-ray", path=str(Path(sys.executable).parent))
    if cosmic_ray is None:
        raise RuntimeError(
            "Install the project's dev dependencies in the active Python environment."
        )
    for action in ("init", "exec"):
        subprocess.run(
            [cosmic_ray, action, config.name, session],
            cwd=workspace,
            env=env,
            check=True,
        )
    report = subprocess.check_output(
        [cosmic_ray, "dump", session], cwd=workspace, env=env, text=True
    )
    return score_report(
        report,
        expected_modules,
        MAY_HAVE_NO_MUTANTS,
        minimum_for=settings.mutation_floor_for,
    )


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "module", nargs="?", help="repository-relative path or unique module stem"
    )
    args = parser.parse_args()
    modules = mutation_modules(ROOT)
    scope = SOURCE_PACKAGE
    if args.module:
        modules = {
            module
            for module in modules
            if args.module in (module.as_posix(), module.stem)
        }
        if len(modules) != 1:
            parser.error(
                f"expected one module for {args.module!r}; use its repository-relative path"
            )
        (scope,) = modules
    try:
        settings = load_verification_settings(ROOT)
    except (KeyError, ValueError) as error:
        parser.error(str(error))
    with TemporaryDirectory(prefix="bible-music-mutations-") as directory:
        return 0 if run_mutations(scope, modules, Path(directory), settings) else 1


if __name__ == "__main__":
    raise SystemExit(main())
