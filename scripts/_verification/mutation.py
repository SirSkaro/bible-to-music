"""Gate each module's confirmed kills in an isolated Cosmic Ray session."""

import argparse
import json
import os
import shlex
import shutil
import subprocess
import sys
from collections import Counter, defaultdict
from collections.abc import Callable, Set
from concurrent.futures import ThreadPoolExecutor
from glob import glob
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import TypedDict

from .config import (
    ROOT,
    SOURCE_PACKAGE,
    load_verification_settings,
    mutation_modules,
    package_test_paths,
    source_packages,
)


class MutationResult(TypedDict):
    worker_outcome: str
    test_outcome: str
    output: str | None


# Cosmic Ray 8.9.0 generates no mutants for these declarations and straight-line use cases.
MAY_HAVE_NO_MUTANTS = frozenset(
    {
        SOURCE_PACKAGE / "app/passage_planning/ports/inbound.py",
        SOURCE_PACKAGE / "app/passage_planning/ports/outbound.py",
        SOURCE_PACKAGE / "app/take_review/browse_takes.py",
        SOURCE_PACKAGE / "app/take_review/errors.py",
        SOURCE_PACKAGE / "app/take_review/export_wav.py",
        SOURCE_PACKAGE / "app/take_review/get_audition_audio.py",
        SOURCE_PACKAGE / "app/take_review/list_saved_take_reviews.py",
        SOURCE_PACKAGE / "app/take_review/listen_to_take.py",
        SOURCE_PACKAGE / "app/take_review/ports/inbound.py",
        SOURCE_PACKAGE / "app/take_review/ports/outbound.py",
        SOURCE_PACKAGE / "desktop_adapter/take_review_gateway_contract.py",
        SOURCE_PACKAGE / "storage_adapter/audio_codec.py",
    }
)
PYTEST_STATUS = "PYTEST_EXIT="
MAX_WORKERS = 4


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
    workspace: Path,
    test_paths: tuple[str, ...],
) -> str:
    shutil.copytree(
        ROOT / "src", workspace / "src", ignore=shutil.ignore_patterns("__pycache__")
    )
    shutil.copytree(
        ROOT / "tests",
        workspace / "tests",
        ignore=shutil.ignore_patterns("__pycache__"),
    )
    shutil.copy2(ROOT / "pyproject.toml", workspace)
    env = {
        **os.environ,
        "PYTHONPATH": str(workspace / "src"),
        "PYTEST_DISABLE_PLUGIN_AUTOLOAD": "1",
    }
    env.pop("PYTEST_ADDOPTS", None)
    pytest_args = [
        "-qx",
        "-p",
        "no:cacheprovider",
        "-m",
        "unit or component",
        *test_paths,
    ]
    try:
        subprocess.run(
            [sys.executable, "-m", "pytest", *pytest_args],
            cwd=workspace,
            env=env,
            check=True,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
        )
    except subprocess.CalledProcessError as error:
        print(f"Baseline failed for {scope}:\n{error.stdout}", file=sys.stderr)
        raise

    # Cosmic Ray calls any nonzero status or timeout a kill. Record pytest's actual verdict.
    test_code = (
        f"import pytest; status = pytest.main({pytest_args!r}); "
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
    return subprocess.check_output(
        [cosmic_ray, "dump", session], cwd=workspace, env=env, text=True
    )


def run_file(module: Path, test_paths: tuple[str, ...]) -> str:
    with TemporaryDirectory(prefix="bible-music-mutations-") as directory:
        return run_mutations(module, Path(directory), test_paths)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    packages = source_packages(ROOT)
    parser.add_argument("package", nargs="?", choices=packages)
    args = parser.parse_args()
    modules = mutation_modules(ROOT)
    try:
        settings = load_verification_settings(ROOT)
    except (KeyError, ValueError) as error:
        parser.error(str(error))

    if unowned := sorted(
        module
        for module in modules
        if module.relative_to(SOURCE_PACKAGE).parts[0] not in packages
    ):
        parser.error(
            f"source files outside verification packages: {', '.join(map(str, unowned))}"
        )

    selected = (args.package,) if args.package else packages
    expected = {
        module
        for module in modules
        if module.relative_to(SOURCE_PACKAGE).parts[0] in selected
    }
    report = run_packages(selected, expected)
    if report is None:
        return 1
    passed = score_report(
        report, expected, MAY_HAVE_NO_MUTANTS, minimum_for=settings.mutation_floor_for
    )
    return 0 if passed else 1


def run_packages(packages: tuple[str, ...], expected: Set[Path]) -> str | None:
    tests_by_file = {}
    for package in packages:
        scope = SOURCE_PACKAGE / package
        if not any(module.is_relative_to(scope) for module in expected):
            continue
        paths = package_test_paths(ROOT, package, ("unit", "component"))
        if not paths:
            print(f"{package}: no package-local unit or component test directories.")
            return None
        print(f"Mutating {package} with {', '.join(paths)}", flush=True)
        # Match Cosmic Ray's package discovery, including any mutable initializers.
        for filename in glob(f"{scope}/**/*.py", root_dir=ROOT, recursive=True):
            tests_by_file[Path(filename)] = paths

    # Start larger files early to reduce the time spent waiting for the final worker.
    files = sorted(
        tests_by_file, key=lambda path: (-(ROOT / path).stat().st_size, path)
    )
    workers = min(MAX_WORKERS, os.process_cpu_count() or 1)
    print(
        f"Running {len(files)} mutation jobs with up to {workers} workers", flush=True
    )
    with ThreadPoolExecutor(max_workers=workers) as executor:
        reports = executor.map(
            run_file, files, (tests_by_file[module] for module in files)
        )
        return "\n".join(report.rstrip() for report in reports if report)


if __name__ == "__main__":
    raise SystemExit(main())
