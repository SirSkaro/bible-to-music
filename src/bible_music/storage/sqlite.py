"""Connection, transaction, and migration handling shared by SQLite adapters."""

import sqlite3
from collections.abc import Iterator
from contextlib import closing, contextmanager
from pathlib import Path


class UnsupportedSchemaVersion(RuntimeError):
    """The production database has a schema this application cannot open."""


@contextmanager
def connect(database: Path) -> Iterator[sqlite3.Connection]:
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


def migrate(database: Path, migrations: tuple[str, ...]) -> None:
    """Apply checked-in SQL in sequence, committing each script with its new version."""
    latest = len(migrations)
    with connect(database) as connection:
        while True:
            with write_transaction(connection):
                (current,) = connection.execute("PRAGMA user_version").fetchone()
                if not 0 <= current <= latest:
                    raise UnsupportedSchemaVersion(
                        f"Database schema version {current} is incompatible. "
                        f"Expected 0 through {latest}."
                    )
                if current == latest:
                    return

                connection.executescript(migrations[current])
                connection.execute(f"PRAGMA user_version = {current + 1}")
