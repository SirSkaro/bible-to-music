"""Serialize admission with changes to both the ledger and workspace recordings."""

from collections.abc import Callable, Iterator
from contextlib import AbstractContextManager, contextmanager
from sqlite3 import Connection, Error, Row

from bible_music.app.production_runs.errors import ProductionRunStorageError
from bible_music.domain.generation_request import GenerationRequest
from bible_music.domain.production_run import (
    ArtistRequest,
    BillableWork,
    Evidence,
    Generation,
    Listening,
    PaidOperation,
    ProductionRun,
    RegionRepair,
    Reservation,
    RunLimits,
    Status,
)
from bible_music.domain.scripture import PassagePlanRevision
from bible_music.domain.take import AudioRevisionRef

from ._song_passage import song_passage_from_row, song_passage_key
from .arrangements import latest_approval
from .recording_storage import read_recording_storage
from .sqlite import write_transaction


class SqliteProductionRuns:
    def __init__(
        self, connect: Callable[[], AbstractContextManager[Connection]]
    ) -> None:
        self._connect = connect

    @contextmanager
    def _workspace(self) -> Iterator[Connection]:
        try:
            with self._connect() as connection:
                yield connection
        except (Error, OverflowError) as error:
            raise ProductionRunStorageError(
                "Could not access the production run."
            ) from error

    def add(self, run: ProductionRun) -> None:
        if run.operations:
            raise ValueError("Start a run with an empty ledger.")
        with self._workspace() as connection, write_transaction(connection):
            _add(connection, run)

    def offline_run(self, plan: PassagePlanRevision) -> ProductionRun | None:
        with self._workspace() as connection:
            return _offline_run(connection, plan)

    def admit(
        self,
        request: GenerationRequest,
        limits: RunLimits,
        operation_id: str,
        maximum_cents: int,
        work: Generation,
    ) -> ProductionRun:
        reservation = Reservation(operation_id, maximum_cents, work)
        with self._workspace() as connection, write_transaction(connection):
            if latest_approval(connection, work.song) != request.approval:
                raise ValueError(
                    "Reopen the latest approved arrangement before generating."
                )
            plan = work.song.plan_revision
            run = _offline_run(connection, plan)
            if run is None:
                run = ProductionRun.create(limits)
                _add(connection, run)
                connection.execute(
                    "INSERT INTO offline_runs (plan_id, plan_revision, run_id) VALUES (?, ?, ?)",
                    (plan.plan_id, plan.revision, run.run_id),
                )
            elif run.limits != limits:
                raise ValueError(
                    "The run limits have changed. Reopen the song passage."
                )
            updated = _reserve(connection, run, reservation)
            connection.execute(
                """INSERT INTO generation_requests
                   (run_id, operation_id, arrangement_id, arrangement_revision,
                    generator, lyrics, prompt, settings)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
                (
                    run.run_id,
                    operation_id,
                    request.approval.arrangement_id,
                    request.approval.revision,
                    request.generator,
                    request.lyrics,
                    request.prompt,
                    request.settings,
                ),
            )
            return updated

    def get(self, run_id: str) -> ProductionRun:
        with self._workspace() as connection:
            return _read_run(connection, run_id)

    def reserve(self, run_id: str, reservation: Reservation) -> ProductionRun:
        with self._workspace() as connection, write_transaction(connection):
            run = _read_run(connection, run_id)
            return _reserve(connection, run, reservation)

    def record(
        self, run_id: str, operation_id: str, evidence: Evidence
    ) -> ProductionRun:
        with self._workspace() as connection, write_transaction(connection):
            updated = _read_run(connection, run_id).record(operation_id, evidence)
            confirmed = updated.operation(operation_id).evidence
            connection.execute(
                """UPDATE paid_operations SET status = ?, job_id = ?, charge_cents = ?
                   WHERE run_id = ? AND operation_id = ?""",
                (
                    confirmed.status.name,
                    confirmed.job_id,
                    confirmed.charge_cents,
                    run_id,
                    operation_id,
                ),
            )
            return updated


def _add(connection: Connection, run: ProductionRun) -> None:
    connection.execute(
        """INSERT INTO production_runs
           (run_id, budget_cents, attempts_per_song, repairs_per_take)
           VALUES (?, ?, ?, ?)""",
        (
            run.run_id,
            run.limits.budget_cents,
            run.limits.attempts_per_song,
            run.limits.repairs_per_take,
        ),
    )


def _reserve(
    connection: Connection, run: ProductionRun, reservation: Reservation
) -> ProductionRun:
    updated = run.reserve(reservation, read_recording_storage(connection))
    _insert_reservation(connection, run.run_id, reservation)
    return updated


def _offline_run(
    connection: Connection, plan: PassagePlanRevision
) -> ProductionRun | None:
    row = connection.execute(
        "SELECT run_id FROM offline_runs WHERE plan_id = ? AND plan_revision = ?",
        (plan.plan_id, plan.revision),
    ).fetchone()
    return _read_run(connection, row["run_id"]) if row else None


def _read_run(connection: Connection, run_id: str) -> ProductionRun:
    rows = connection.execute(
        """
        SELECT r.budget_cents, r.attempts_per_song, r.repairs_per_take, op.*
        FROM production_runs AS r
        LEFT JOIN paid_operations AS op USING (run_id)
        WHERE r.run_id = ? ORDER BY op.position
        """,
        (run_id,),
    )
    first = rows.fetchone()
    if first is None:
        raise KeyError(run_id)
    # A run with no operations contributes one empty row through the left join.
    operations = (
        ()
        if first["operation_id"] is None
        else (_operation(first), *map(_operation, rows))
    )
    return ProductionRun.reconstitute(
        run_id,
        RunLimits(
            first["budget_cents"], first["attempts_per_song"], first["repairs_per_take"]
        ),
        operations,
    )


def _operation(row: Row) -> PaidOperation:
    work = _work(row)
    evidence = Evidence(Status[row["status"]], row["job_id"], row["charge_cents"])
    return PaidOperation(
        Reservation(row["operation_id"], row["maximum_cents"], work), evidence
    )


def _insert_reservation(
    connection: Connection, run_id: str, request: Reservation
) -> None:
    song = (None, None, None, None, None)
    choices = take = revision = None
    match request.work:
        case Generation(passage, choices):
            kind = "generation"
            song = song_passage_key(passage)
        case ArtistRequest():
            kind = "artist"
        case Listening(audio):
            kind = "listening"
            take, revision = audio.take_id, audio.revision
        case RegionRepair(parent):
            kind = "region_repair"
            take, revision = parent.take_id, parent.revision
    connection.execute(
        """INSERT INTO paid_operations
           (run_id, operation_id, maximum_cents, kind, plan_id, plan_revision, edition,
            source_start, source_stop, choices, take_id, audio_revision)
           VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
        (
            run_id,
            request.operation_id,
            request.maximum_cents,
            kind,
            *song,
            choices,
            take,
            revision,
        ),
    )


def _work(row: Row) -> BillableWork:
    match row["kind"]:
        case "generation":
            return Generation(song_passage_from_row(row), row["choices"])
        case "artist":
            return ArtistRequest()
        case "listening":
            return Listening(AudioRevisionRef(row["take_id"], row["audio_revision"]))
        case "region_repair":
            return RegionRepair(AudioRevisionRef(row["take_id"], row["audio_revision"]))
        case _:
            raise ProductionRunStorageError("Unknown paid operation.")
