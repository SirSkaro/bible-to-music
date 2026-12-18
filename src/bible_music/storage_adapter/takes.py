"""Persist registered takes and retrieve their exact arrangements and audio."""

import json
from collections.abc import Callable
from contextlib import AbstractContextManager
from hashlib import sha256
from sqlite3 import SQLITE_FULL, Connection, Error, Row

from bible_music.app.generation.errors import RegistrationFailed
from bible_music.app.take_review.errors import (
    TakeAudioUnavailable,
    TakeReviewStorageError,
)
from bible_music.domain.arrangement import (
    Arrangement,
    ArrangementRevision,
)
from bible_music.domain.generation_request import (
    GeneratedPerformance,
    GenerationRequest,
)
from bible_music.domain.scripture import SongPassage
from bible_music.domain.take import AudioRevision, AudioRevisionRef, Repair, Take

from ._song_passage import SONG_PASSAGE_FILTER, song_passage_from_row, song_passage_key
from .arrangements import load_arrangement
from .audio_codec import AudioCodec, AudioCodecError
from .production_runs import read_request
from .sqlite import write_transaction

_WAV_UNAVAILABLE = "WAV unavailable for this audio revision."
_REPAIR_LINEAGE = """
    SELECT repair.revision, repair.parent_revision,
           repair.duration_ms, repair.join_cues_ms, audio.sha256
    FROM take_audio_repairs AS repair
    JOIN take_audio_revisions AS audio USING (take_id, revision)
    WHERE repair.take_id = ?
    ORDER BY repair.position
"""
_REGISTERED_TAKE_PASSAGES = """
    FROM registered_takes AS take
    JOIN arrangement_revisions AS arrangement
      ON arrangement.arrangement_id = take.arrangement_id
     AND arrangement.revision = take.arrangement_revision
    JOIN take_audio_revisions AS audio
      ON audio.take_id = take.take_id AND audio.revision = take.audio_revision
"""


class SqliteTakeStore:
    def __init__(
        self,
        connect: Callable[[], AbstractContextManager[Connection]],
        codec: AudioCodec,
    ) -> None:
        self._connect = connect
        self._codec = codec

    def register_take(self, take: Take, wav: bytes) -> None:
        """Store a take and its original WAV against an existing arrangement."""
        self._register(take, wav, None)

    def register_generated_take(
        self,
        run_id: str,
        operation_id: str,
        take: Take,
        performance: GeneratedPerformance,
    ) -> str:
        try:
            return self._register(
                take, performance.wav, (run_id, operation_id, performance.result_id)
            )
        except TakeReviewStorageError as error:
            raise RegistrationFailed(str(error)) from error

    def _register(
        self, take: Take, wav: bytes, result: tuple[str, str, str] | None
    ) -> str:
        original = take.original_audio
        reference = original.ref
        arrangement = take.arrangement_revision
        try:
            if result is not None:
                with self._connect() as connection:
                    existing = _registered_result(connection, result)
                if existing is not None:
                    return existing
            payload = self._verified_payload(original, wav)
            with self._connect() as connection, write_transaction(connection):
                if result is not None:
                    # Another window may have registered it while the codec ran.
                    existing = _registered_result(connection, result)
                    if existing is not None:
                        return existing
                connection.execute(
                    """
                    INSERT INTO registered_takes (take_id, audio_revision, arrangement_id,
                                                  arrangement_revision)
                    VALUES (?, ?, ?, ?)
                    """,
                    (
                        reference.take_id,
                        reference.revision,
                        arrangement.arrangement_id,
                        arrangement.revision,
                    ),
                )
                _insert_recording(connection, original, payload)
                if result is not None:
                    _link_result(connection, take, result)
                return reference.take_id
        except Error as error:
            if error.sqlite_errorcode == SQLITE_FULL and result is not None:
                raise RegistrationFailed(
                    "The workspace disk is full. Free disk space. "
                    "Resume generation to retry retrieval while the recording is available."
                ) from error
            raise TakeReviewStorageError(
                f"Could not register take {reference.take_id!r}."
            ) from error

    def generation_for_take(
        self, take_id: str
    ) -> tuple[str, str, GenerationRequest] | None:
        try:
            with self._connect() as connection:
                row = connection.execute(
                    """SELECT request.* FROM generation_results
                       JOIN generation_requests AS request USING (run_id, operation_id)
                       WHERE take_id = ?""",
                    (take_id,),
                ).fetchone()
                if row is None:
                    return None
                return row["run_id"], row["operation_id"], read_request(row)
        except (Error, ValueError) as error:
            raise TakeReviewStorageError(
                "Could not read the generation request."
            ) from error

    def record_repair(self, revision: AudioRevision, wav: bytes) -> None:
        """Atomically append one verified repaired recording and its lineage."""
        repair = revision.repair
        reference = revision.ref
        if repair is None or repair.parent.take_id != reference.take_id:
            raise TakeReviewStorageError("A repair needs a parent from the same take.")
        payload = self._verified_payload(revision, wav)
        try:
            with self._connect() as connection, write_transaction(connection):
                if not _registered_parent(connection, repair.parent):
                    raise TakeReviewStorageError("The repair parent is unavailable.")
                _insert_recording(connection, revision, payload)
                connection.execute(
                    """
                    INSERT INTO take_audio_repairs (
                        take_id, revision, parent_revision, duration_ms, join_cues_ms
                    ) VALUES (?, ?, ?, ?, ?)
                    """,
                    (
                        reference.take_id,
                        reference.revision,
                        repair.parent.revision,
                        repair.duration_ms,
                        json.dumps(repair.join_cues_ms),
                    ),
                )
        except Error as error:
            raise TakeReviewStorageError(
                f"Could not record repair for take {reference.take_id!r}."
            ) from error

    def _verified_payload(self, revision: AudioRevision, wav: bytes) -> bytes:
        if sha256(wav).hexdigest() != revision.sha256:
            raise TakeReviewStorageError(
                "The supplied WAV does not match the take's checksum."
            )
        try:
            payload = self._codec.encode(wav)
            restored = self._codec.decode(payload)
        except AudioCodecError as error:
            raise TakeReviewStorageError(
                f"Could not encode and verify the WAV for take {revision.ref.take_id!r}."
            ) from error
        if restored != wav:
            raise TakeReviewStorageError(
                "The restored WAV differs from the supplied WAV."
            )
        return payload

    def find_take_with_arrangement(self, take_id: str) -> tuple[Take, Arrangement]:
        try:
            with self._connect() as connection:
                row = _find_take_row(connection, take_id)
                if row is None:
                    raise KeyError(take_id)
                take = _take(row, _read_repairs(connection, take_id))
                return take, load_arrangement(connection, take.arrangement_revision)
        except Error as error:
            raise TakeReviewStorageError(f"Could not read take {take_id!r}.") from error

    def list_registered_takes(self) -> tuple[tuple[SongPassage, str], ...]:
        try:
            with self._connect() as connection:
                rows = connection.execute(
                    f"""
                    SELECT take.take_id, arrangement.plan_id, arrangement.plan_revision,
                           arrangement.edition, arrangement.source_start, arrangement.source_stop
                    {_REGISTERED_TAKE_PASSAGES}
                    ORDER BY arrangement.plan_id, arrangement.plan_revision,
                             arrangement.edition, arrangement.source_start,
                             arrangement.source_stop, take.take_id
                    """
                )
                return tuple(
                    (song_passage_from_row(row), row["take_id"]) for row in rows
                )
        except Error as error:
            raise TakeReviewStorageError("Could not list registered takes.") from error

    def list_take_ids_for_song_passage(self, passage: SongPassage) -> tuple[str, ...]:
        try:
            with self._connect() as connection:
                return read_song_passage_take_ids(connection, passage)
        except Error as error:
            raise TakeReviewStorageError(
                "Could not list takes for the song passage."
            ) from error

    def load(self, audio_revision: AudioRevisionRef) -> tuple[Take, Arrangement]:
        take_id = audio_revision.take_id
        try:
            with self._connect() as connection:
                row = _find_take_row(connection, take_id)
                if row is None:
                    raise KeyError(audio_revision)
                take = _take(row, _read_repairs(connection, take_id))
                take.audio_revision(audio_revision)
                return take, load_arrangement(connection, take.arrangement_revision)
        except Error as error:
            raise TakeReviewStorageError(f"Could not load take {take_id!r}.") from error

    def read_audio(self, audio_revision: AudioRevisionRef) -> bytes:
        try:
            with self._connect() as connection:
                row = connection.execute(
                    """
                    SELECT sha256, payload FROM take_audio_revisions
                    WHERE take_id = ? AND revision = ?
                    """,
                    (audio_revision.take_id, audio_revision.revision),
                ).fetchone()
        except Error as error:
            raise TakeReviewStorageError(
                f"Could not read the WAV for take {audio_revision.take_id!r}."
            ) from error
        if row is None:
            raise TakeAudioUnavailable(_WAV_UNAVAILABLE)
        try:
            wav = self._codec.decode(row["payload"])
        except AudioCodecError as error:
            raise TakeAudioUnavailable(_WAV_UNAVAILABLE) from error
        if sha256(wav).hexdigest() != row["sha256"]:
            raise TakeAudioUnavailable(_WAV_UNAVAILABLE)
        return wav


def read_song_passage_take_ids(
    connection: Connection, passage: SongPassage
) -> tuple[str, ...]:
    rows = connection.execute(
        f"""
        SELECT take.take_id
        {_REGISTERED_TAKE_PASSAGES}
        WHERE {SONG_PASSAGE_FILTER}
        ORDER BY take.take_id
        """,
        song_passage_key(passage),
    )
    return tuple(row["take_id"] for row in rows)


def _find_take_row(connection: Connection, take_id: str) -> Row | None:
    return connection.execute(
        """
        SELECT take.take_id, take.audio_revision, take.arrangement_id,
               take.arrangement_revision, audio.sha256
        FROM registered_takes AS take
        JOIN take_audio_revisions AS audio
          ON audio.take_id = take.take_id AND audio.revision = take.audio_revision
        WHERE take.take_id = ?
        """,
        (take_id,),
    ).fetchone()


def _take(row: Row, repairs: tuple[AudioRevision, ...]) -> Take:
    return Take.reconstitute(
        row["take_id"],
        ArrangementRevision(row["arrangement_id"], row["arrangement_revision"]),
        row["audio_revision"],
        row["sha256"],
        repairs=repairs,
    )


def _read_repairs(connection: Connection, take_id: str) -> tuple[AudioRevision, ...]:
    rows = connection.execute(_REPAIR_LINEAGE, (take_id,))
    return tuple(
        AudioRevision(
            AudioRevisionRef(take_id, row["revision"]),
            row["sha256"],
            Repair(
                AudioRevisionRef(take_id, row["parent_revision"]),
                row["duration_ms"],
                tuple(json.loads(row["join_cues_ms"])),
            ),
        )
        for row in rows
    )


def _registered_parent(connection: Connection, parent: AudioRevisionRef) -> bool:
    identity = (parent.take_id, parent.revision)
    (exists,) = connection.execute(
        """
        SELECT EXISTS (
            SELECT 1 FROM registered_takes WHERE take_id = ? AND audio_revision = ?
            UNION ALL
            SELECT 1 FROM take_audio_repairs WHERE take_id = ? AND revision = ?
        )
        """,
        (*identity, *identity),
    ).fetchone()
    return bool(exists)


def _insert_recording(
    connection: Connection, revision: AudioRevision, payload: bytes
) -> None:
    connection.execute(
        """
        INSERT INTO take_audio_revisions (take_id, revision, sha256, payload)
        VALUES (?, ?, ?, ?)
        """,
        (revision.ref.take_id, revision.ref.revision, revision.sha256, payload),
    )


def _registered_result(
    connection: Connection, result: tuple[str, str, str]
) -> str | None:
    row = connection.execute(
        """SELECT take_id FROM generation_results
           WHERE run_id = ? AND operation_id = ? AND result_id = ? AND unavailable IS NULL""",
        result,
    ).fetchone()
    if row is None:
        raise TakeReviewStorageError("No matching generation slot for this take.")
    return row["take_id"]


def _link_result(
    connection: Connection, take: Take, result: tuple[str, str, str]
) -> None:
    run_id, operation_id, result_id = result
    approval = take.arrangement_revision
    linked = connection.execute(
        """UPDATE generation_results SET take_id = ?
           WHERE run_id = ? AND operation_id = ? AND result_id = ?
             AND take_id IS NULL AND unavailable IS NULL
             AND EXISTS (
                SELECT 1 FROM generation_requests AS request
                WHERE request.run_id = generation_results.run_id
                  AND request.operation_id = generation_results.operation_id
                  AND arrangement_id = ? AND arrangement_revision = ?)""",
        (
            take.original_audio.ref.take_id,
            run_id,
            operation_id,
            result_id,
            approval.arrangement_id,
            approval.revision,
        ),
    )
    if not linked.rowcount:
        raise TakeReviewStorageError("No matching generation slot for this take.")
