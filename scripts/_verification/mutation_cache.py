"""Reuse confirmed Cosmic Ray kills using source and killing-test fingerprints."""

import hashlib
import json
import os
import platform
import shutil
import sqlite3
import sys
from collections.abc import Mapping
from dataclasses import dataclass
from importlib.metadata import distributions
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import NotRequired, TypedDict, TypeIs

from .mutation_pytest import PYTEST_STATUS

CACHE_HIT = "MUTATION_CACHE_HIT"
TREES = ("src", "tests")


@dataclass(frozen=True)
class HistoryInputs:
    shared: str
    snapshot: str
    files: Mapping[str, str]


class CachedKill(TypedDict):
    diff: str
    module: str
    source_digest: str
    snapshot: str
    test_nodeid: NotRequired[str]
    test_digest: NotRequired[str]


def copy_inputs(root: Path, destination: Path) -> None:
    for tree in TREES:
        shutil.copytree(
            root / tree,
            destination / tree,
            ignore=shutil.ignore_patterns("__pycache__"),
        )
    shutil.copy2(root / "pyproject.toml", destination)


def file_digest(path: Path) -> str:
    with path.open("rb") as contents:
        return hashlib.file_digest(contents, "sha256").hexdigest()


def toolchain() -> dict[str, object]:
    python = Path(sys.executable)
    bin_path = os.pathsep.join((str(python.parent), *os.get_exec_path()))
    executables = {"python": file_digest(python)}
    for name in ("cosmic-ray", "wavpack", "wvunpack"):
        if binary := shutil.which(name, path=bin_path):
            executables[name] = file_digest(Path(binary))

    return {
        "platform": platform.platform(),
        "python": (str(python), sys.version),
        "sqlite": sqlite3.sqlite_version,
        "executables": executables,
        "packages": sorted(
            (
                package.name or "",
                package.version or "",
                package.read_text("RECORD") or "",
                package.read_text("direct_url.json") or "",
            )
            for package in distributions()
        ),
        "env": {
            name: value
            for name, value in os.environ.items()
            if name in {"PATH", "HOME", "TMPDIR", "LANG", "TZ"}
            or name.startswith(("LD_", "DYLD_", "PYTHON", "PYTEST", "QT_", "LC_"))
        },
    }


def digest_json(value: object) -> str:
    data = json.dumps(value, sort_keys=True, default=str).encode("utf-8")
    return hashlib.sha256(data).hexdigest()


def fingerprint_inputs(snapshot: Path) -> HistoryInputs:
    files = {
        path.relative_to(snapshot).as_posix(): digest_json(
            (file_digest(path), path.stat().st_mode)
        )
        for path in snapshot.rglob("*")
        if path.is_file()
    }
    verification = {
        path.name: file_digest(path) for path in Path(__file__).parent.glob("*.py")
    }
    shared_files = {
        relative: digest
        for relative, digest in files.items()
        if not relative.endswith(".py")
        or Path(relative).name in {"conftest.py", "__init__.py"}
    }
    shared = digest_json((shared_files, verification, toolchain()))
    return HistoryInputs(shared, digest_json((shared, files)), files)


def mutation_key(mutation: Mapping[str, object]) -> str:
    return digest_json(mutation)


def test_file_digest(inputs: HistoryInputs, nodeid: str) -> str | None:
    test_path, separator, _ = nodeid.partition("::")
    if separator and test_path.startswith("tests/"):
        return inputs.files.get(test_path)
    return None


def is_cached_kill(entry: object) -> TypeIs[CachedKill]:
    return (
        isinstance(entry, dict)
        and all(
            isinstance(entry.get(key), str)
            for key in ("diff", "module", "source_digest", "snapshot")
        )
        and all(
            key not in entry or isinstance(entry[key], str)
            for key in ("test_nodeid", "test_digest")
        )
    )


def matches_inputs(kill: CachedKill, inputs: HistoryInputs) -> bool:
    if inputs.files.get(kill["module"]) != kill["source_digest"]:
        return False
    if kill["snapshot"] == inputs.snapshot:
        return True
    digest = test_file_digest(inputs, kill.get("test_nodeid", ""))
    return digest is not None and digest == kill.get("test_digest")


def load_cached_kills(path: Path, inputs: HistoryInputs) -> dict[str, CachedKill]:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return {}
    except (OSError, ValueError) as error:
        print(f"Ignoring mutation history at {path}: {error}", file=sys.stderr)
        return {}
    if not isinstance(data, dict) or data.get("shared") != inputs.shared:
        return {}
    kills = data.get("kills")
    if not isinstance(kills, dict):
        return {}
    return {
        key: kill
        for key, kill in kills.items()
        if is_cached_kill(kill) and matches_inputs(kill, inputs)
    }


def save_cached_kills(
    path: Path, inputs: HistoryInputs, kills: Mapping[str, CachedKill]
) -> None:
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        with TemporaryDirectory(dir=path.parent) as directory:
            output = Path(directory) / path.name
            output.write_text(
                json.dumps({"shared": inputs.shared, "kills": kills}),
                encoding="utf-8",
            )
            output.replace(path)
    except OSError as error:
        print(f"Could not save mutation history at {path}: {error}", file=sys.stderr)


def restore_cached_kills(session: Path, kills: Mapping[str, CachedKill]) -> int:
    from attrs import asdict
    from cosmic_ray.work_db import WorkDB, use_db
    from cosmic_ray.work_item import TestOutcome, WorkerOutcome, WorkResult

    restored = 0
    with use_db(session, WorkDB.Mode.open) as database:
        for job in database.work_items:
            (mutation,) = job.mutations
            key = mutation_key(asdict(mutation))
            if (kill := kills.get(key)) and kill["module"] == str(mutation.module_path):
                database.set_result(
                    job.job_id,
                    WorkResult(
                        worker_outcome=WorkerOutcome.NORMAL,
                        test_outcome=TestOutcome.KILLED,
                        output=f"{CACHE_HIT}\n{PYTEST_STATUS}1\n",
                        diff=kill["diff"],
                    ),
                )
                restored += 1
    return restored
