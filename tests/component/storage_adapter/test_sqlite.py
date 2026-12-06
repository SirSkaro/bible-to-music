import sqlite3

import pytest

from bible_music.storage_adapter.sqlite import (
    UnsupportedSchemaVersion,
    initialize_schema,
    migrate,
    write_transaction,
)

pytestmark = [pytest.mark.component, pytest.mark.q1]

CREATE_REVIEWS = """
CREATE TABLE reviews (id TEXT PRIMARY KEY);
INSERT INTO reviews VALUES ('first');
"""
ADD_REVIEW = "INSERT INTO reviews VALUES ('second');"


def test_pending_migrations_apply_in_order_and_run_once(
    connection: sqlite3.Connection,
) -> None:
    migrate(connection, (CREATE_REVIEWS, ADD_REVIEW))
    (version,) = connection.execute("PRAGMA user_version").fetchone()
    assert version == 2
    migrate(connection, (CREATE_REVIEWS, ADD_REVIEW))
    assert [
        row["id"] for row in connection.execute("SELECT id FROM reviews ORDER BY id")
    ] == ["first", "second"]


def test_failed_migration_leaves_the_prior_version_and_data_intact(
    connection: sqlite3.Connection,
) -> None:
    bad_migration = ADD_REVIEW + "INSERT INTO missing_table VALUES ('third');"

    with pytest.raises(sqlite3.OperationalError, match="no such table: missing_table"):
        migrate(connection, (CREATE_REVIEWS, bad_migration))

    (version,) = connection.execute("PRAGMA user_version").fetchone()
    assert version == 1
    assert [row["id"] for row in connection.execute("SELECT id FROM reviews")] == [
        "first"
    ]

    migrate(connection, (CREATE_REVIEWS, ADD_REVIEW))
    (version,) = connection.execute("PRAGMA user_version").fetchone()
    assert version == 2


@pytest.mark.parametrize("version", [-1, 4])
def test_an_incompatible_version_is_rejected_before_startup_writes(
    connection: sqlite3.Connection, version: int
) -> None:
    connection.execute(f"PRAGMA user_version = {version}")

    with pytest.raises(
        UnsupportedSchemaVersion, match=f"version {version} is incompatible"
    ):
        initialize_schema(connection)

    assert tuple(connection.execute("PRAGMA user_version").fetchone()) == (version,)
    assert connection.execute("SELECT name FROM sqlite_master").fetchall() == []


def test_constraint_failure_rolls_back_an_open_connection_and_allows_retry(
    connection: sqlite3.Connection,
) -> None:
    connection.executescript("""
        CREATE TABLE reviews (id TEXT PRIMARY KEY);
        INSERT INTO reviews VALUES ('first');
        CREATE TABLE findings (review_id TEXT REFERENCES reviews(id));
        """)

    with (
        pytest.raises(sqlite3.IntegrityError, match="FOREIGN KEY constraint failed"),
        write_transaction(connection),
    ):
        connection.executemany(
            "INSERT INTO findings VALUES (?)", (("first",), ("missing",))
        )

    with write_transaction(connection):
        connection.execute("INSERT INTO findings VALUES ('first')")

    assert connection.execute("SELECT count(*) FROM findings").fetchone()[0] == 1
