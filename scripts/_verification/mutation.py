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
from .mutation_cache import (
    CACHE_HIT,
    CachedKill,
    HistoryInputs,
    copy_inputs,
    fingerprint_inputs,
    load_cached_kills,
    mutation_key,
    restore_cached_kills,
    save_cached_kills,
    test_file_digest,
)
from .mutation_pytest import PYTEST_STATUS, killing_test

PYTEST_OPTIONS = ("-qx", "-p", "no:cacheprovider", "-m", "unit or component")
FULL_TIMEOUT = 10


class MutationResult(TypedDict):
    worker_outcome: str
    test_outcome: str
    output: str | None


# Cosmic Ray 8.9.0 can generate no mutants for these declarations, mappings, and use cases.
MAY_HAVE_NO_MUTANTS = frozenset(
    {
        SOURCE_PACKAGE / "app/arranging/errors.py",
        SOURCE_PACKAGE / "app/arranging/ports/inbound.py",
        SOURCE_PACKAGE / "app/arranging/ports/outbound.py",
        SOURCE_PACKAGE / "app/deletion_impact.py",
        SOURCE_PACKAGE / "app/generation/errors.py",
        SOURCE_PACKAGE / "app/generation/ports/inbound.py",
        SOURCE_PACKAGE / "app/generation/ports/outbound.py",
        SOURCE_PACKAGE / "app/passage_planning/delete_passage_plan.py",
        SOURCE_PACKAGE / "app/passage_planning/errors.py",
        SOURCE_PACKAGE / "app/passage_planning/list_passages.py",
        SOURCE_PACKAGE / "app/passage_planning/ports/inbound.py",
        SOURCE_PACKAGE / "app/passage_planning/ports/outbound.py",
        SOURCE_PACKAGE / "app/passage_planning/preview_passage.py",
        SOURCE_PACKAGE / "app/passage_planning/save_passage.py",
        SOURCE_PACKAGE / "app/production_objectives/errors.py",
        SOURCE_PACKAGE / "app/production_objectives/mapping/objective.py",
        SOURCE_PACKAGE / "app/production_objectives/ports/inbound.py",
        SOURCE_PACKAGE / "app/production_objectives/ports/outbound.py",
        SOURCE_PACKAGE / "app/production_runs/errors.py",
        SOURCE_PACKAGE / "app/production_runs/ports/inbound.py",
        SOURCE_PACKAGE / "app/production_runs/ports/outbound.py",
        SOURCE_PACKAGE / "app/settings/errors.py",
        SOURCE_PACKAGE / "app/settings/ports/inbound.py",
        SOURCE_PACKAGE / "app/settings/ports/outbound.py",
        SOURCE_PACKAGE / "app/song_passage_view.py",
        SOURCE_PACKAGE / "app/take_review/browse_takes.py",
        SOURCE_PACKAGE / "app/take_review/clean_up_song_passage.py",
        SOURCE_PACKAGE / "app/take_review/delete_take.py",
        SOURCE_PACKAGE / "app/take_review/errors.py",
        SOURCE_PACKAGE / "app/take_review/export_wav.py",
        SOURCE_PACKAGE / "app/take_review/get_audition_audio.py",
        SOURCE_PACKAGE / "app/take_review/list_saved_take_reviews.py",
        SOURCE_PACKAGE / "app/take_review/listen_to_take.py",
        SOURCE_PACKAGE / "app/take_review/mapping/finalist_views.py",
        SOURCE_PACKAGE / "app/take_review/mapping/rubric_review_view.py",
        SOURCE_PACKAGE / "app/take_review/mapping/song_passage_cleanup.py",
        SOURCE_PACKAGE / "app/take_review/ports/inbound.py",
        SOURCE_PACKAGE / "app/take_review/recording_storage.py",
        SOURCE_PACKAGE / "app/views.py",
        SOURCE_PACKAGE / "main/production.py",
        SOURCE_PACKAGE / "storage_adapter/_song_passage.py",
        SOURCE_PACKAGE / "storage_adapter/audio_codec.py",
    }
)
MAX_WORKERS = 4


def mutation_command(
    workspace: Path, test_paths: tuple[str, ...], *, record_killing_test: bool
) -> str:
    pytest_args = [*PYTEST_OPTIONS, *test_paths]
    if record_killing_test:
        shutil.copy2(Path(__file__).with_name("mutation_pytest.py"), workspace)
        test_code = (
            f"from mutation_pytest import main; raise SystemExit(main({pytest_args!r}))"
        )
        return shlex.join((sys.executable, "-c", test_code))
    # Cosmic Ray calls any nonzero status or timeout a kill. Record pytest's actual verdict.
    test_code = (
        f"import pytest; status = pytest.main({pytest_args!r}); "
        f"print({PYTEST_STATUS!r} + str(int(status))); raise SystemExit(status)"
    )
    return shlex.join((sys.executable, "-c", test_code))


def confirmed_kills(report: str, inputs: HistoryInputs) -> dict[str, CachedKill]:
    kills = {}
    for line in report.splitlines():
        job, result = json.loads(line)
        if pytest_status(result) != "killed" or not isinstance(result["diff"], str):
            continue
        output = result["output"]
        if output.startswith(f"{CACHE_HIT}\n"):
            continue
        (mutation,) = job["mutations"]
        module = mutation["module_path"]
        kill = CachedKill(
            diff=result["diff"],
            module=module,
            source_digest=inputs.files[module],
            snapshot=inputs.snapshot,
        )
        if (nodeid := killing_test(output)) and (
            digest := test_file_digest(inputs, nodeid)
        ):
            kill.update(test_nodeid=nodeid, test_digest=digest)
        kills[mutation_key(mutation)] = kill
    return kills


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
    root: Path,
    workspace: Path,
    test_paths: tuple[str, ...],
    cached_kills: Mapping[str, CachedKill] | None,
) -> str:
    started = perf_counter()
    copy_inputs(root, workspace)
    copied = perf_counter()
    env = {
        **os.environ,
        "PYTHONPATH": str(workspace / "src"),
        "PYTEST_DISABLE_PLUGIN_AUTOLOAD": "1",
    }
    env.pop("PYTEST_ADDOPTS", None)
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
    # An edit with the same timestamp and size could otherwise reuse clean bytecode.
    cache = workspace / scope.parent / "__pycache__"
    for compiled in cache.glob(f"{scope.stem}.*.pyc"):
        compiled.unlink()
    test_command = mutation_command(
        workspace, test_paths, record_killing_test=cached_kills is not None
    )
    config = workspace / "mutation.toml"
    config.write_text(
        "[cosmic-ray]\n"
        f"module-path = {json.dumps(scope.as_posix())}\n"
        f"test-command = {json.dumps(test_command, ensure_ascii=False)}\n"
        f"timeout = {FULL_TIMEOUT}.0\n"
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
    subprocess.run(
        [cosmic_ray, "init", config.name, session], cwd=workspace, env=env, check=True
    )
    inventory_done = perf_counter()
    reused = (
        restore_cached_kills(workspace / session, cached_kills) if cached_kills else 0
    )
    restored = perf_counter()
    subprocess.run(
        [cosmic_ray, "exec", config.name, session], cwd=workspace, env=env, check=True
    )
    execution_done = perf_counter()
    report = subprocess.check_output(
        [cosmic_ray, "dump", session], cwd=workspace, env=env, text=True
    )
    print(
        f"{scope}: {len(report.splitlines())} mutants in {perf_counter() - started:.2f}s "
        f"(copy {copied - started:.2f}s, baseline {baseline_done - copied:.2f}s, "
        f"inventory {inventory_done - execution_started:.2f}s, "
        f"cache {restored - inventory_done:.2f}s, "
        f"Cosmic Ray tests {execution_done - restored:.2f}s, "
        f"{reused} cached kills)",
        flush=True,
    )
    return report


def run_file(
    module: Path,
    test_paths: tuple[str, ...],
    *,
    root: Path,
    cached_kills: Mapping[str, CachedKill] | None,
) -> str:
    with TemporaryDirectory(prefix="bible-music-mutations-") as directory:
        return run_mutations(module, root, Path(directory), test_paths, cached_kills)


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
        help="use a custom history file instead of .pytest_cache/bible-music-mutation.json",
    )
    args = parser.parse_args()
    if args.history is None:
        history = os.environ.get("BIBLE_MUSIC_MUTATION_HISTORY")
        if history == "off":
            return run_gate(parser, args, ROOT)
        args.history = (
            Path(history)
            if history
            else ROOT / ".pytest_cache/bible-music-mutation.json"
        )
    with TemporaryDirectory(prefix="bible-music-mutation-inputs-") as directory:
        snapshot = Path(directory).resolve()
        copy_inputs(ROOT, snapshot)
        return run_gate(parser, args, snapshot)


def run_gate(
    parser: argparse.ArgumentParser, args: argparse.Namespace, root: Path
) -> int:
    packages = source_packages(root)
    modules = mutation_modules(root)
    try:
        settings = load_verification_settings(root)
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
    inputs = fingerprint_inputs(root) if args.history is not None else None
    cached_kills = load_cached_kills(args.history, inputs) if inputs else None
    report = run_packages(root, selected, expected, cached_kills)
    if report is None:
        return 1
    if args.report is not None:
        args.report.write_text(report, encoding="utf-8")
    passed = score_report(
        report, expected, MAY_HAVE_NO_MUTANTS, minimum_for=settings.mutation_floor_for
    )
    if inputs is not None and cached_kills is not None:
        hits = report.count(json.dumps(f"{CACHE_HIT}\n{PYTEST_STATUS}1\n"))
        print(
            f"Mutation evidence: {hits} cached kills, {len(report.splitlines()) - hits} fresh verdicts"
        )
        if passed:
            save_cached_kills(
                args.history, inputs, cached_kills | confirmed_kills(report, inputs)
            )
    return 0 if passed else 1


def run_packages(
    root: Path,
    packages: tuple[str, ...],
    expected: Set[Path],
    cached_kills: Mapping[str, CachedKill] | None,
) -> str | None:
    tests_by_file = {}
    for package in packages:
        scope = SOURCE_PACKAGE / package
        if not any(module.is_relative_to(scope) for module in expected):
            continue
        paths = package_test_paths(root, package, ("unit", "component"))
        if not paths:
            print(f"{package}: no package-local unit or component test directories.")
            return None
        print(f"Mutating {package} with {', '.join(paths)}", flush=True)
        # Match Cosmic Ray's package discovery, including any mutable initializers.
        for filename in glob(f"{scope}/**/*.py", root_dir=root, recursive=True):
            tests_by_file[Path(filename)] = paths

    # Start larger files early to reduce the time spent waiting for the final worker.
    files = sorted(
        tests_by_file, key=lambda path: (-(root / path).stat().st_size, path)
    )
    workers = min(MAX_WORKERS, os.process_cpu_count() or 1)
    print(
        f"Running {len(files)} mutation jobs with up to {workers} workers", flush=True
    )
    started = perf_counter()
    with ThreadPoolExecutor(max_workers=workers) as executor:
        reports = executor.map(
            partial(run_file, root=root, cached_kills=cached_kills),
            files,
            (tests_by_file[module] for module in files),
        )
        report = "\n".join(report.rstrip() for report in reports if report)
    print(f"Mutation jobs finished in {perf_counter() - started:.2f}s", flush=True)
    return report


if __name__ == "__main__":
    raise SystemExit(main())
