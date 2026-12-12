"""Persist registered takes and retrieve their exact arrangements and audio."""

import json
from collections import defaultdict
from collections.abc import Callable
from contextlib import AbstractContextManager
from hashlib import sha256
from sqlite3 import Connection, Error, Row

from bible_music.app.take_review.errors import (
    TakeAudioUnavailable,
    TakeReviewStorageError,
)
from bible_music.domain.arrangement import (
    Arrangement,
    ArrangementRevision,
    LyricPlacement,
)
from bible_music.domain.scripture import (
    PassagePlanRevision,
    ScriptureRange,
    SongPassage,
)
from bible_music.domain.take import AudioRevision, AudioRevisionRef, Take

from .audio_codec import AudioCodec, AudioCodecError
from .sqlite import write_transaction

_WAV_UNAVAILABLE = "WAV unavailable for this audio revision."
_REPAIR_LINEAGE = """
    SELECT repair.take_id, repair.revision, repair.parent_revision,
           repair.duration_ms, repair.join_cues_ms, audio.sha256
    FROM take_audio_repairs AS repair
    JOIN take_audio_revisions AS audio USING (take_id, revision)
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
        original = take.original_audio
        reference = original.ref
        payload = self._verified_payload(original, wav)
        arrangement = take.arrangement_revision
        try:
            with self._connect() as connection, write_transaction(connection):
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
        except Error as error:
            raise TakeReviewStorageError(
                f"Could not register take {reference.take_id!r}."
            ) from error

    def record_repair(self, revision: AudioRevision, wav: bytes) -> None:
        """Atomically append one verified repaired recording and its lineage."""
        parent = revision.parent
        reference = revision.ref
        if parent is None or parent.take_id != reference.take_id:
            raise TakeReviewStorageError("A repair needs a parent from the same take.")
        payload = self._verified_payload(revision, wav)
        try:
            with self._connect() as connection, write_transaction(connection):
                if not _registered_parent(connection, parent):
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
                        parent.revision,
                        revision.duration_ms,
                        json.dumps(revision.join_cues_ms),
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
                repairs = _repair_lineages(connection, take_id)
                take = _take(row, tuple(repairs[take_id]))
                return take, _load_arrangement(connection, take.arrangement_revision)
        except Error as error:
            raise TakeReviewStorageError(f"Could not read take {take_id!r}.") from error

    def find_arrangement(self, revision: ArrangementRevision) -> Arrangement:
        try:
            with self._connect() as connection:
                return _load_arrangement(connection, revision)
        except Error as error:
            raise TakeReviewStorageError(
                f"Could not read arrangement {revision.arrangement_id!r} "
                f"revision {revision.revision!r}."
            ) from error

    def list_registered_takes(self) -> tuple[tuple[SongPassage, Take], ...]:
        try:
            with self._connect() as connection:
                rows = connection.execute(
                    """
                    SELECT take.take_id, take.audio_revision, take.arrangement_id,
                           take.arrangement_revision, arrangement.plan_id,
                           arrangement.plan_revision, arrangement.edition,
                           arrangement.source_start, arrangement.source_stop, audio.sha256
                    FROM registered_takes AS take
                    JOIN arrangement_revisions AS arrangement
                      ON arrangement.arrangement_id = take.arrangement_id
                     AND arrangement.revision = take.arrangement_revision
                    JOIN take_audio_revisions AS audio
                      ON audio.take_id = take.take_id AND audio.revision = take.audio_revision
                    ORDER BY arrangement.plan_id, arrangement.plan_revision,
                             arrangement.edition, arrangement.source_start,
                             arrangement.source_stop, take.take_id
                    """
                )
                repairs = _repair_lineages(connection)
                return tuple(
                    (_song_passage(row), _take(row, tuple(repairs[row["take_id"]])))
                    for row in rows
                )
        except Error as error:
            raise TakeReviewStorageError("Could not list registered takes.") from error

    def load(self, audio_revision: AudioRevisionRef) -> tuple[Take, Arrangement]:
        take_id = audio_revision.take_id
        try:
            with self._connect() as connection:
                row = _find_take_row(connection, take_id)
                if row is None:
                    raise KeyError(audio_revision)
                repairs = _repair_lineages(connection, take_id)
                take = _take(row, tuple(repairs[take_id]))
                take.audio_revision(audio_revision)
                return take, _load_arrangement(connection, take.arrangement_revision)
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


def _repair_lineages(
    connection: Connection, take_id: str | None = None
) -> defaultdict[str, list[AudioRevision]]:
    where = "" if take_id is None else "WHERE repair.take_id = ?"
    parameters = () if take_id is None else (take_id,)
    rows = connection.execute(
        f"{_REPAIR_LINEAGE} {where} ORDER BY repair.position", parameters
    )
    lineages: defaultdict[str, list[AudioRevision]] = defaultdict(list)
    for row in rows:
        key = row["take_id"]
        lineages[key].append(
            AudioRevision(
                AudioRevisionRef(key, row["revision"]),
                row["sha256"],
                parent=AudioRevisionRef(key, row["parent_revision"]),
                duration_ms=row["duration_ms"],
                join_cues_ms=tuple(json.loads(row["join_cues_ms"])),
            )
        )
    return lineages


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


def _song_passage(row: Row) -> SongPassage:
    return SongPassage(
        PassagePlanRevision(row["plan_id"], row["plan_revision"]),
        ScriptureRange(row["edition"], row["source_start"], row["source_stop"]),
    )


def _load_arrangement(
    connection: Connection, revision: ArrangementRevision
) -> Arrangement:
    parameters = (revision.arrangement_id, revision.revision)
    row = connection.execute(
        "SELECT * FROM arrangement_revisions WHERE arrangement_id = ? AND revision = ?",
        parameters,
    ).fetchone()
    if row is None:
        raise KeyError(revision)

    edition = row["edition"]
    placements = connection.execute(
        """
        SELECT * FROM arrangement_placements
        WHERE arrangement_id = ? AND arrangement_revision = ? ORDER BY position
        """,
        parameters,
    )
    return Arrangement.reconstitute(
        revision.arrangement_id,
        revision.revision,
        _song_passage(row),
        tuple(json.loads(row["scripture_words"])),
        tuple(_placement(placement, edition) for placement in placements),
    )


def _placement(row: Row, edition: str) -> LyricPlacement:
    return LyricPlacement(
        row["section"],
        row["voice"],
        ScriptureRange(edition, row["source_start"], row["source_stop"]),
        bool(row["repeat"]),
        echo_of=row["echo_of"],
        overlaps_with=row["overlaps_with"],
    )
