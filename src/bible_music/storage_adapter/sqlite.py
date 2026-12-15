"""Connection, transaction, and migration handling shared by SQLite adapters."""

import sqlite3
from collections.abc import Iterator
from contextlib import closing, contextmanager
from importlib.resources import files
from pathlib import Path
from typing import Union

_MIGRATIONS = (
    "0001_create_take_reviews.sql",
    "0002_register_takes.sql",
    "0003_store_audio_revisions.sql",
    "0004_store_wavpack.sql",
    "0005_store_opaque_audio_payloads.sql",
    "0006_store_omitted_phrases.sql",
    "0007_store_lyric_differences.sql",
    "0008_store_unresolved_lyric_findings.sql",
    "0009_store_review_creation_dates.sql",
    "0010_require_review_creation_dates.sql",
    "0011_store_overlapping_vocals.sql",
    "0012_store_repair_lineage.sql",
    "0013_store_finalists.sql",
    "0014_store_passage_plans.sql",
    "0015_store_recording_limit.sql",
    "0016_require_supplied_scripture.sql",
    "0017_explicit_lyric_origins.sql",
    "0018_approve_arrangements.sql",
)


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
    """Apply the packaged production schema on an open connection."""
    # Earlier workspaces also reported version 18 but kept treatments on approvals.
    columns = {
        name
        for (name,) in connection.execute(
            "SELECT name FROM pragma_table_info('arrangement_revisions')"
        )
    }
    if columns and "structure" not in columns:
        raise UnsupportedSchemaVersion(
            "This database lacks arrangement treatments. Open a new workspace database."
        )
    directory = files("bible_music.storage_adapter").joinpath("migrations")
    migrate(
        connection,
        tuple(
            directory.joinpath(name).read_text(encoding="utf-8") for name in _MIGRATIONS
        ),
    )


def migrate(connection: sqlite3.Connection, migrations: tuple[str, ...]) -> None:
    """Apply checked-in SQL in sequence, committing each script with its new version."""
    latest = len(migrations)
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
