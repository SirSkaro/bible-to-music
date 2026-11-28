import sqlite3
from pathlib import Path

import pytest

from bible_music.composition import open_saved_take_reviews
from bible_music.storage.sqlite import (
    UnsupportedSchemaVersion,
    connect,
    migrate,
    write_transaction,
)

CREATE_REVIEWS = """
CREATE TABLE reviews (id TEXT PRIMARY KEY);
INSERT INTO reviews VALUES ('first');
"""
ADD_REVIEW = "INSERT INTO reviews VALUES ('second');"


def test_pending_migrations_apply_in_order_and_run_once(tmp_path: Path) -> None:
    database = tmp_path / "production.sqlite3"
    migrate(database, (CREATE_REVIEWS, ADD_REVIEW))
    migrate(database, (CREATE_REVIEWS, ADD_REVIEW))

    with connect(database) as connection:
        (version,) = connection.execute("PRAGMA user_version").fetchone()
        assert version == 2
        assert [
            row["id"]
            for row in connection.execute("SELECT id FROM reviews ORDER BY id")
        ] == ["first", "second"]


def test_failed_migration_leaves_the_prior_version_and_data_intact(
    tmp_path: Path,
) -> None:
    database = tmp_path / "production.sqlite3"
    bad_migration = ADD_REVIEW + "INSERT INTO missing_table VALUES ('third');"

    with pytest.raises(sqlite3.OperationalError, match="no such table: missing_table"):
        migrate(database, (CREATE_REVIEWS, bad_migration))

    with connect(database) as connection:
        (version,) = connection.execute("PRAGMA user_version").fetchone()
        assert version == 1
        assert [row["id"] for row in connection.execute("SELECT id FROM reviews")] == [
            "first"
        ]

    migrate(database, (CREATE_REVIEWS, ADD_REVIEW))
    with connect(database) as connection:
        (version,) = connection.execute("PRAGMA user_version").fetchone()
        assert version == 2


@pytest.mark.parametrize("version", [-1, 2])
def test_an_incompatible_version_is_rejected_before_startup_writes(
    tmp_path: Path, version: int
) -> None:
    database = tmp_path / "production.sqlite3"
    with connect(database) as connection:
        connection.execute(f"PRAGMA user_version = {version}")

    with pytest.raises(
        UnsupportedSchemaVersion, match=f"version {version} is incompatible"
    ):
        open_saved_take_reviews(database)

    with connect(database) as connection:
        assert tuple(connection.execute("PRAGMA user_version").fetchone()) == (version,)
        assert connection.execute("SELECT name FROM sqlite_master").fetchall() == []


def test_constraint_failure_rolls_back_an_open_connection_and_allows_retry(
    tmp_path: Path,
) -> None:
    database = tmp_path / "production.sqlite3"
    with connect(database) as connection:
        connection.executescript("""
            CREATE TABLE reviews (id TEXT PRIMARY KEY);
            INSERT INTO reviews VALUES ('first');
            CREATE TABLE findings (review_id TEXT REFERENCES reviews(id));
            """)

        with (
            pytest.raises(
                sqlite3.IntegrityError, match="FOREIGN KEY constraint failed"
            ),
            write_transaction(connection),
        ):
            connection.executemany(
                "INSERT INTO findings VALUES (?)", (("first",), ("missing",))
            )

        with write_transaction(connection):
            connection.execute("INSERT INTO findings VALUES ('first')")

        assert connection.execute("SELECT count(*) FROM findings").fetchone()[0] == 1
