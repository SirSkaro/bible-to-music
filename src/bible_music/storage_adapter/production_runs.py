"""Serialize admission with changes to both the ledger and workspace recordings."""

from collections.abc import Callable, Iterator
from contextlib import AbstractContextManager, contextmanager
from itertools import groupby
from operator import itemgetter
from sqlite3 import Connection, Error, Row

from bible_music.app.production_runs.errors import ProductionRunStorageError
from bible_music.domain.arrangement import ArrangementRevision
from bible_music.domain.generation_progress import (
    GenerationProgress,
    GenerationReport,
    ProviderAccount,
    Recording,
)
from bible_music.domain.generation_request import GenerationRequest, GeneratorIdentity
from bible_music.domain.production_run import (
    ArtistRequest,
    BillableWork,
    Evidence,
    Generation,
    GenerationQuote,
    Listening,
    PaidOperation,
    PriceBasis,
    ProductionRun,
    RegionRepair,
    RequestPrice,
    Reservation,
    RunLimits,
    Status,
)
from bible_music.domain.scripture import PassagePlanRevision, SongPassage
from bible_music.domain.take import AudioRevisionRef

from ._song_passage import SONG_PASSAGE_FILTER, song_passage_from_row, song_passage_key
from .arrangements import latest_approval
from .preferences import read_preference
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
        quote: GenerationQuote,
        limits: RunLimits,
        operation_id: str,
    ) -> ProductionRun:
        request, work = quote.request, quote.work
        reservation = Reservation(operation_id, quote.price, work)
        with self._workspace() as connection, write_transaction(connection):
            preferred = read_preference(connection)
            if preferred is not None and preferred != request.generator:
                raise ValueError(
                    "The preferred generator changed. Inspect the new offer."
                )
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
                    provider, generator, model, lyrics, prompt, settings, lead_vocal)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (
                    run.run_id,
                    operation_id,
                    request.approval.arrangement_id,
                    request.approval.revision,
                    request.generator.provider,
                    request.generator.engine,
                    request.generator.model,
                    request.lyrics,
                    request.prompt,
                    request.settings,
                    request.lead_vocal,
                ),
            )
            return updated

    def bind_account(
        self,
        run_id: str,
        operation_id: str,
        quote: GenerationQuote,
        account: ProviderAccount,
    ) -> None:
        with self._workspace() as connection, write_transaction(connection):
            current = _progress(connection, run_id, operation_id)
            expected = Reservation(operation_id, quote.price, quote.work)
            if (
                current.request != quote.request
                or current.operation.reservation != expected
            ):
                raise ValueError("The quote differs from the admitted request.")
            current.bind_account(account)
            connection.execute(
                """UPDATE generation_requests SET account_id = ?
                   WHERE run_id = ? AND operation_id = ?""",
                (account.account_id, run_id, operation_id),
            )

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
            _save_evidence(connection, run_id, updated.operation(operation_id))
            return updated

    def progress(self, run_id: str, operation_id: str) -> GenerationProgress:
        with self._workspace() as connection:
            return _progress(connection, run_id, operation_id)

    def generations(self, song: SongPassage) -> tuple[GenerationProgress, ...]:
        with self._workspace() as connection:
            return tuple(
                _generations(connection, SONG_PASSAGE_FILTER, song_passage_key(song))
            )

    def mark_unavailable(
        self, run_id: str, operation_id: str, result_id: str, reason: str
    ) -> None:
        with self._workspace() as connection, write_transaction(connection):
            connection.execute(
                """UPDATE generation_results SET unavailable = ?
                   WHERE run_id = ? AND operation_id = ? AND result_id = ?
                     AND take_id IS NULL AND unavailable IS NULL""",
                (reason, run_id, operation_id, result_id),
            )

    def record_progress(
        self, run_id: str, operation_id: str, report: GenerationReport
    ) -> GenerationProgress:
        with self._workspace() as connection, write_transaction(connection):
            current = _progress(connection, run_id, operation_id)
            updated = current.advance(report)
            if current.operation != updated.operation:
                _save_evidence(connection, run_id, updated.operation)
            if current.recordings != updated.recordings:
                connection.execute(
                    """UPDATE generation_requests SET results_known = 1
                       WHERE run_id = ? AND operation_id = ?""",
                    (run_id, operation_id),
                )
                connection.executemany(
                    """INSERT INTO generation_results (run_id, operation_id, result_id)
                       VALUES (?, ?, ?)""",
                    ((run_id, operation_id, result) for result in updated.pending),
                )
            return updated


def _save_evidence(
    connection: Connection, run_id: str, operation: PaidOperation
) -> None:
    confirmed = operation.evidence
    connection.execute(
        """UPDATE paid_operations SET status = ?, job_id = ?, charge_mills = ?
           WHERE run_id = ? AND operation_id = ?""",
        (
            confirmed.status.name,
            confirmed.job_id,
            confirmed.charge_mills,
            run_id,
            operation.reservation.operation_id,
        ),
    )


def read_request(row: Row) -> GenerationRequest:
    return GenerationRequest(
        ArrangementRevision(row["arrangement_id"], row["arrangement_revision"]),
        GeneratorIdentity(row["provider"], row["generator"], row["model"]),
        row["lyrics"],
        row["prompt"],
        row["settings"],
        row["lead_vocal"],
    )


def _progress(
    connection: Connection, run_id: str, operation_id: str
) -> GenerationProgress:
    rows = _generations(
        connection, "op.run_id = ? AND op.operation_id = ?", (run_id, operation_id)
    )
    try:
        return next(rows)
    except StopIteration as error:
        raise ProductionRunStorageError("Generation request unavailable.") from error


def _generations(
    connection: Connection, condition: str, parameters: tuple[object, ...]
) -> Iterator[GenerationProgress]:
    rows = connection.execute(
        f"""SELECT op.*, request.*, result.result_id, result.take_id AS saved, result.unavailable
            FROM paid_operations AS op
            JOIN generation_requests AS request USING (run_id, operation_id)
            LEFT JOIN generation_results AS result USING (run_id, operation_id)
            WHERE {condition}
            ORDER BY op.position, result.position""",
        parameters,
    )
    for _, group in groupby(rows, itemgetter("position")):
        first, *others = group
        recordings = None
        if first["results_known"]:
            recordings = tuple(
                Recording(row["result_id"], row["saved"], row["unavailable"])
                for row in (first, *others)
                if row["result_id"] is not None
            )
        yield GenerationProgress(
            first["run_id"],
            read_request(first),
            _operation(first),
            recordings,
            ProviderAccount(first["provider"], first["account_id"])
            if first["account_id"] is not None
            else None,
        )


def _add(connection: Connection, run: ProductionRun) -> None:
    connection.execute(
        """INSERT INTO production_runs
           (run_id, budget_mills, attempts_per_song, repairs_per_take)
           VALUES (?, ?, ?, ?)""",
        (
            run.run_id,
            run.limits.budget_mills,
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
        SELECT r.budget_mills, r.attempts_per_song, r.repairs_per_take, op.*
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
            first["budget_mills"], first["attempts_per_song"], first["repairs_per_take"]
        ),
        operations,
    )


def _operation(row: Row) -> PaidOperation:
    work = _work(row)
    evidence = Evidence(Status[row["status"]], row["job_id"], row["charge_mills"])
    return PaidOperation(
        Reservation(
            row["operation_id"],
            RequestPrice(row["price_mills"], PriceBasis(row["price_basis"])),
            work,
        ),
        evidence,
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
           (run_id, operation_id, price_mills, price_basis, kind, plan_id, plan_revision, edition,
            source_start, source_stop, choices, take_id, audio_revision)
           VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
        (
            run_id,
            request.operation_id,
            request.price.mills,
            request.price.basis.value,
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
