"""Measure stored recording bytes and persist the workspace's recording limit."""

from collections.abc import Callable
from contextlib import AbstractContextManager
from pathlib import Path
from shutil import disk_usage
from sqlite3 import Connection, Error

from bible_music.app.take_review.errors import TakeReviewStorageError
from bible_music.domain.recording_storage import (
    RecordingLimit,
    WorkspaceRecordingStorage,
)
from bible_music.domain.scripture import PassagePlanRevision

from .sqlite import write_transaction


class SqliteRecordingStorage:
    def __init__(
        self, connect: Callable[[], AbstractContextManager[Connection]]
    ) -> None:
        self._connect = connect

    def read_recording_storage(self) -> WorkspaceRecordingStorage:
        try:
            with self._connect() as connection:
                return _read_recording_storage(connection)
        except Error as error:
            raise TakeReviewStorageError(
                "Could not read workspace recording usage."
            ) from error

    def set_recording_limit(self, limit: RecordingLimit) -> WorkspaceRecordingStorage:
        try:
            with self._connect() as connection, write_transaction(connection):
                connection.execute(
                    "UPDATE workspace_recording_limit SET limit_bytes = ? WHERE singleton = 1",
                    (limit.bytes,),
                )
                return _read_recording_storage(connection)
        except OverflowError:
            raise ValueError("The recording limit is too large.") from None
        except Error as error:
            raise TakeReviewStorageError(
                "Could not save the workspace recording limit."
            ) from error


class LocalWorkspaceDiskSpace:
    def __init__(self, database: Path) -> None:
        self._database = database

    def free_bytes(self) -> int | None:
        try:
            return disk_usage(self._database).free
        except OSError:
            return None


def _read_recording_storage(connection: Connection) -> WorkspaceRecordingStorage:
    snapshot = connection.execute("""
        WITH usage_by_plan AS (
            SELECT planned.plan_id, planned.plan_revision,
                   SUM(length(audio.payload)) AS used_bytes
            FROM take_audio_revisions AS audio
            LEFT JOIN takes_on_planned_song_passages AS planned USING (take_id)
            GROUP BY planned.plan_id, planned.plan_revision
        )
        SELECT config.limit_bytes, usage.plan_id, usage.plan_revision,
               COALESCE(usage.used_bytes, 0) AS used_bytes
        FROM workspace_recording_limit AS config
        LEFT JOIN usage_by_plan AS usage ON true
        ORDER BY usage.plan_id, usage.plan_revision
        """)
    first = next(snapshot)
    rows = (first, *snapshot)
    return WorkspaceRecordingStorage(
        RecordingLimit(first["limit_bytes"]),
        sum(row["used_bytes"] for row in rows),
        tuple(
            (
                PassagePlanRevision(row["plan_id"], row["plan_revision"]),
                row["used_bytes"],
            )
            for row in rows
            if row["plan_id"] is not None
        ),
    )
