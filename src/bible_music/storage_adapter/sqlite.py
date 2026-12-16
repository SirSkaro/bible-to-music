"""Connection, transaction, and schema handling shared by SQLite adapters."""

import sqlite3
from collections.abc import Iterator
from contextlib import closing, contextmanager
from functools import cache
from importlib.resources import files
from pathlib import Path
from typing import Union


class UnsupportedSchemaVersion(RuntimeError):
    """The production database has a schema this application cannot open."""


@contextmanager
def connect(database: Union[Path, str]) -> Iterator[sqlite3.Connection]:
    with closing(sqlite3.connect(database, autocommit=True)) as connection:
        connection.execute("PRAGMA foreign_keys = ON")
        connection.row_factory = sqlite3.Row
        yield connection


@contextmanager
def write_transaction(connection: sqlite3.Connection) -> Iterator[None]:
    connection.execute("BEGIN IMMEDIATE")
    try:
        yield
        connection.execute("COMMIT")
    finally:
        if connection.in_transaction:
            connection.execute("ROLLBACK")


def initialize_schema(connection: sqlite3.Connection) -> None:
    """Create a new workspace atomically or reopen an existing one."""
    if connection.in_transaction:
        raise sqlite3.OperationalError(
            "Initialize the workspace before starting a transaction."
        )
    # In sqlite3's legacy mode executescript would first commit our BEGIN IMMEDIATE.
    previous = connection.autocommit
    try:
        connection.autocommit = True
        with write_transaction(connection):
            _initialize_workspace(connection)
    finally:
        connection.autocommit = previous


def _initialize_workspace(connection: sqlite3.Connection) -> None:
    schema = files(__package__).joinpath("schema.sql").read_text(encoding="utf-8")
    existing = _definitions(connection)
    (application_id,) = connection.execute("PRAGMA application_id").fetchone()
    (version,) = connection.execute("PRAGMA user_version").fetchone()
    if not existing and not application_id and not version:
        connection.executescript(schema)
        return

    if not application_id and existing == _current_definitions(schema):
        limit = connection.execute(
            "SELECT 1 FROM main.workspace_recording_limit WHERE singleton = 1"
        ).fetchone()
        if limit is not None:
            return

    raise UnsupportedSchemaVersion(
        "This database is incompatible. Open a new workspace database."
    )


@cache
def _current_definitions(schema: str) -> frozenset[str]:
    # Let SQLite interpret the packaged SQL without writing to an existing workspace.
    with connect(":memory:") as reference:
        reference.executescript(schema)
        return _definitions(reference)


def _definitions(connection: sqlite3.Connection) -> frozenset[str]:
    rows = connection.execute(
        "SELECT sql FROM main.sqlite_schema WHERE name NOT GLOB 'sqlite_*'"
    )
    return frozenset(" ".join(sql.split()) for (sql,) in rows)
