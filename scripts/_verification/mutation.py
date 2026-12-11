"""Gate each module's confirmed kills in an isolated Cosmic Ray session."""

import argparse
import json
import os
import shlex
import shutil
import subprocess
import sys
from collections import Counter, defaultdict
from collections.abc import Callable, Mapping, Set
from concurrent.futures import ThreadPoolExecutor
from functools import partial
from glob import glob
from pathlib import Path
from tempfile import TemporaryDirectory
from time import perf_counter
from typing import TypedDict

from .config import (
    ROOT,
    SOURCE_PACKAGE,
    load_verification_settings,
    mutation_modules,
    package_test_paths,
    source_packages,
)
from .mutation_pytest import (
    CANDIDATES_FILE,
    FULL_TIMEOUT,
    HISTORY_HIT,
    KILLING_TEST,
    PROBE_TIMEOUT,
    PYTEST_OPTIONS,
    PYTEST_STATUS,
    probe,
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
MAX_WORKERS = 4

type History = dict[str, dict[str, str]]


def load_history(path: Path) -> History:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return {}
    except (OSError, ValueError) as error:
        print(f"Ignoring mutation history at {path}: {error}", file=sys.stderr)
        return {}
    if not isinstance(data, dict):
        return {}
    return {
        module: {key: node for key, node in entries.items() if isinstance(node, str)}
        for module, entries in data.items()
        if isinstance(entries, dict)
    }


def save_history(path: Path, history: History, report: str) -> None:
    refreshed: History = {}
    for line in report.splitlines():
        job, result = json.loads(line)
        (mutation,) = job["mutations"]
        entries = refreshed.setdefault(mutation["module_path"], {})
        if pytest_status(result) != "killed":
            continue
        output_lines = result["output"].splitlines()
        if len(output_lines) >= 2 and output_lines[-2].startswith(KILLING_TEST):
            digest, nodeid = json.loads(output_lines[-2].removeprefix(KILLING_TEST))
            entries[digest] = nodeid
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        with TemporaryDirectory(dir=path.parent) as directory:
            output = Path(directory) / path.name
            output.write_text(json.dumps(history | refreshed), encoding="utf-8")
            output.replace(path)
    except OSError as error:
        print(f"Could not save mutation history at {path}: {error}", file=sys.stderr)


def history_command(
    scope: Path,
    workspace: Path,
    test_paths: tuple[str, ...],
    env: dict[str, str],
    history: Mapping[str, str],
) -> tuple[str, int]:
    runner = Path(__file__).with_name("mutation_pytest.py")
    entrypoint = workspace / runner.name
    shutil.copy2(runner, entrypoint)
    eligible = set()
    for nodeid in set(history.values()):
        test_file = Path(nodeid.partition("::")[0])
        if ".." not in test_file.parts and any(
            test_file.is_relative_to(path) for path in test_paths
        ):
            if probe(nodeid, clean=True, workspace=workspace, env=env):
                eligible.add(nodeid)
    candidates = {key: node for key, node in history.items() if node in eligible}
    if not candidates:
        return (
            shlex.join(
                (sys.executable, str(entrypoint), "record", str(scope), *test_paths)
            ),
            FULL_TIMEOUT,
        )
    (workspace / CANDIDATES_FILE).write_text(json.dumps(candidates), encoding="utf-8")
    return (
        shlex.join(
            (sys.executable, str(entrypoint), "history", str(scope), *test_paths)
        ),
        PROBE_TIMEOUT + FULL_TIMEOUT + 2,
    )


def mutation_command(
    scope: Path,
    workspace: Path,
    test_paths: tuple[str, ...],
    env: dict[str, str],
    history: Mapping[str, str] | None,
) -> tuple[str, int]:
    if history is not None:
        return history_command(scope, workspace, test_paths, env, history)
    pytest_args = [*PYTEST_OPTIONS, *test_paths]
    # Cosmic Ray calls any nonzero status or timeout a kill. Record pytest's actual verdict.
    test_code = (
        f"import pytest; status = pytest.main({pytest_args!r}); "
        f"print({PYTEST_STATUS!r} + str(int(status))); raise SystemExit(status)"
    )
    return shlex.join((sys.executable, "-c", test_code)), FULL_TIMEOUT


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
    history: Mapping[str, str] | None,
) -> str:
    started = perf_counter()
    shutil.copytree(
        ROOT / "src", workspace / "src", ignore=shutil.ignore_patterns("__pycache__")
    )
    shutil.copytree(
        ROOT / "tests",
        workspace / "tests",
        ignore=shutil.ignore_patterns("__pycache__"),
    )
    shutil.copy2(ROOT / "pyproject.toml", workspace)
    copied = perf_counter()
    env = {
        **os.environ,
        "PYTHONPATH": str(workspace / "src"),
        "PYTEST_DISABLE_PLUGIN_AUTOLOAD": "1",
    }
    env.pop("PYTEST_ADDOPTS", None)
    if history is not None:
        env.pop("PYTHONPYCACHEPREFIX", None)
    try:
        subprocess.run(
            [sys.executable, "-m", "pytest", *PYTEST_OPTIONS, *test_paths],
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

    baseline_done = perf_counter()
    if history is not None:
        # The baseline's test bytecode is reusable. Source bytecode for the file
        # about to be mutated could hide an edit with the same timestamp and size.
        cache = workspace / scope.parent / "__pycache__"
        for compiled in cache.glob(f"{scope.stem}.*.pyc"):
            compiled.unlink()
        env["PYTHONDONTWRITEBYTECODE"] = "1"
    test_command, timeout = mutation_command(scope, workspace, test_paths, env, history)
    config = workspace / "mutation.toml"
    config.write_text(
        "[cosmic-ray]\n"
        f"module-path = {json.dumps(scope.as_posix())}\n"
        f"test-command = {json.dumps(test_command, ensure_ascii=False)}\n"
        f"timeout = {timeout}.0\n"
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
    execution_started = perf_counter()
    for action in ("init", "exec"):
        subprocess.run(
            [cosmic_ray, action, config.name, session],
            cwd=workspace,
            env=env,
            check=True,
        )
    execution_done = perf_counter()
    report = subprocess.check_output(
        [cosmic_ray, "dump", session], cwd=workspace, env=env, text=True
    )
    print(
        f"{scope}: {len(report.splitlines())} mutants in {perf_counter() - started:.2f}s "
        f"(copy {copied - started:.2f}s, baseline {baseline_done - copied:.2f}s, "
        f"history checks {execution_started - baseline_done:.2f}s, "
        f"Cosmic Ray {execution_done - execution_started:.2f}s, "
        f"{report.count(HISTORY_HIT)} history hits)",
        flush=True,
    )
    return report


def run_file(
    module: Path, test_paths: tuple[str, ...], *, history: History | None
) -> str:
    with TemporaryDirectory(prefix="bible-music-mutations-") as directory:
        previous = None if history is None else history.get(module.as_posix(), {})
        return run_mutations(module, Path(directory), test_paths, previous)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    packages = source_packages(ROOT)
    parser.add_argument("package", nargs="?", choices=packages)
    parser.add_argument(
        "--report",
        type=Path,
        default=os.environ.get("BIBLE_MUSIC_MUTATION_REPORT") or None,
        help="write the Cosmic Ray JSONL results",
    )
    parser.add_argument(
        "--history",
        type=Path,
        default=os.environ.get("BIBLE_MUSIC_MUTATION_HISTORY") or None,
        help="learn and retry killing tests using a local history file",
    )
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
    history = load_history(args.history) if args.history is not None else None
    report = run_packages(selected, expected, history)
    if report is None:
        return 1
    if args.report is not None:
        args.report.write_text(report, encoding="utf-8")
    passed = score_report(
        report, expected, MAY_HAVE_NO_MUTANTS, minimum_for=settings.mutation_floor_for
    )
    if passed and history is not None:
        save_history(args.history, history, report)
    return 0 if passed else 1


def run_packages(
    packages: tuple[str, ...], expected: Set[Path], history: History | None
) -> str | None:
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
    started = perf_counter()
    with ThreadPoolExecutor(max_workers=workers) as executor:
        reports = executor.map(
            partial(run_file, history=history),
            files,
            (tests_by_file[module] for module in files),
        )
        report = "\n".join(report.rstrip() for report in reports if report)
    print(f"Mutation jobs finished in {perf_counter() - started:.2f}s", flush=True)
    return report


if __name__ == "__main__":
    raise SystemExit(main())
