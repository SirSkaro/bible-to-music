"""Reuse confirmed Cosmic Ray kills for a matching local verification snapshot."""

import hashlib
import json
import os
import platform
import shutil
import sqlite3
import sys
from collections.abc import Mapping
from importlib.metadata import distributions
from pathlib import Path
from tempfile import TemporaryDirectory

PYTEST_STATUS = "PYTEST_EXIT="
CACHE_HIT = "MUTATION_CACHE_HIT"
TREES = ("src", "tests")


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


def fingerprint_inputs(snapshot: Path) -> str:
    files = {
        path.relative_to(snapshot).as_posix(): (file_digest(path), path.stat().st_mode)
        for path in snapshot.rglob("*")
        if path.is_file()
    }
    verification = {
        path.name: file_digest(path) for path in Path(__file__).parent.glob("*.py")
    }
    return digest_json((files, verification, toolchain()))


def mutation_key(mutation: Mapping[str, object]) -> str:
    return digest_json(mutation)


def load_cached_kills(path: Path, fingerprint: str) -> dict[str, str]:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return {}
    except (OSError, ValueError) as error:
        print(f"Ignoring mutation history at {path}: {error}", file=sys.stderr)
        return {}
    if not isinstance(data, dict) or data.get("fingerprint") != fingerprint:
        return {}
    kills = data.get("kills")
    if not isinstance(kills, dict) or not all(
        isinstance(diff, str) for diff in kills.values()
    ):
        return {}
    return kills


def save_cached_kills(path: Path, fingerprint: str, kills: Mapping[str, str]) -> None:
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        with TemporaryDirectory(dir=path.parent) as directory:
            output = Path(directory) / path.name
            output.write_text(
                json.dumps({"fingerprint": fingerprint, "kills": kills}),
                encoding="utf-8",
            )
            output.replace(path)
    except OSError as error:
        print(f"Could not save mutation history at {path}: {error}", file=sys.stderr)


def restore_cached_kills(session: Path, kills: Mapping[str, str]) -> int:
    from attrs import asdict
    from cosmic_ray.work_db import WorkDB, use_db
    from cosmic_ray.work_item import TestOutcome, WorkerOutcome, WorkResult

    restored = 0
    with use_db(session, WorkDB.Mode.open) as database:
        for job in database.work_items:
            (mutation,) = job.mutations
            key = mutation_key(asdict(mutation))
            if key in kills:
                database.set_result(
                    job.job_id,
                    WorkResult(
                        worker_outcome=WorkerOutcome.NORMAL,
                        test_outcome=TestOutcome.KILLED,
                        output=f"{CACHE_HIT}\n{PYTEST_STATUS}1\n",
                        diff=kills[key],
                    ),
                )
                restored += 1
    return restored
