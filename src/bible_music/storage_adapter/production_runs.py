"""Serialize admission with changes to both the ledger and workspace recordings."""

from collections.abc import Callable, Iterator
from contextlib import AbstractContextManager, contextmanager
from itertools import groupby
from operator import itemgetter
from sqlite3 import Connection, Error, Row
from typing import Final

from bible_music.app.production_runs.errors import ProductionRunStorageError
from bible_music.domain.arrangement import ArrangementRevision
from bible_music.domain.generation_progress import (
    GenerationProgress,
    GenerationReport,
    Recording,
)
from bible_music.domain.generation_request import GenerationRequest, GeneratorIdentity
from bible_music.domain.production_objective import BatchAuthority, BatchIntervention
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
from bible_music.domain.usd import USD

from ._song_passage import SONG_PASSAGE_FILTER, song_passage_from_row, song_passage_key
from .arrangements import latest_approval
from .preferences import read_preference
from .production_objectives import latest_objective
from .recording_storage import read_recording_storage
from .sqlite import write_transaction

# Match the whole operation so a partial delivery still includes its saved results.
OUTSTANDING_GENERATION = """
    ((op.status <> 'REJECTED' AND coalesce(request.results_known, 0) = 0
      AND request.delivery_loss IS NULL)
     OR EXISTS (SELECT 1 FROM generation_results AS pending
                WHERE pending.run_id = op.run_id AND pending.operation_id = op.operation_id
                  AND pending.take_id IS NULL AND pending.unavailable IS NULL))
"""


class SqliteProductionRuns:
    # One INTEGER column holds one amount. Derived totals can be larger.
    max_ledger_amount: Final = USD(2**63 - 1)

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

    @contextmanager
    def _snapshot(self) -> Iterator[Connection]:
        with self._workspace() as connection:
            connection.execute("BEGIN")
            try:
                yield connection
            finally:
                connection.execute("ROLLBACK")

    def generation_snapshot(
        self, song: SongPassage
    ) -> tuple[ProductionRun | None, tuple[GenerationProgress, ...]]:
        with self._snapshot() as connection:
            linked = _linked_run_id(connection, song.plan_revision)
            if linked is None:
                return None, ()
            return _read_run(connection, linked), _song_history(connection, song)

    def run_for_plan(
        self, plan: PassagePlanRevision, *, run_id: str | None = None
    ) -> ProductionRun | None:
        with self._snapshot() as connection:
            return _resolve_run(connection, _linked_run_id(connection, plan), run_id)

    def admit(
        self,
        quote: GenerationQuote,
        limits: RunLimits,
        operation_id: str,
        *,
        run_id: str | None = None,
        automatic_review: bool = False,
    ) -> ProductionRun:
        with self._workspace() as connection, write_transaction(connection):
            return _admit(
                connection, quote, limits, operation_id, run_id, automatic_review, None
            )

    def batch_snapshot(
        self, song: SongPassage, objective_id: str
    ) -> tuple[BatchAuthority, ProductionRun | None]:
        with self._snapshot() as connection:
            batch = _batch(connection, song, objective_id)
            linked = _linked_run_id(connection, song.plan_revision)
            return batch, _resolve_run(connection, linked, None)

    def intervene(
        self, song: SongPassage, objective_id: str, action: BatchIntervention
    ) -> BatchAuthority:
        with self._workspace() as connection, write_transaction(connection):
            updated = _batch(connection, song, objective_id).intervene(action)
            connection.execute(
                "UPDATE production_delegations SET last_intervention = ? WHERE objective_id = ?",
                (action.value, objective_id),
            )
            return updated

    def admit_delegated(
        self,
        quote: GenerationQuote,
        limits: RunLimits,
        operation_id: str,
        *,
        objective_id: str,
        delegation: GenerationQuote | None = None,
    ) -> ProductionRun:
        with self._workspace() as connection, write_transaction(connection):
            batch = _batch(connection, quote.work.song, objective_id)
            if delegation is not None:
                batch = batch.delegate(delegation)
            batch.require_request(quote)
            run = _admit(
                connection,
                quote,
                limits,
                operation_id,
                None,
                batch.objective.automatic_review,
                objective_id,
            )
            if delegation is not None:
                connection.execute(
                    """INSERT INTO production_delegations
                       (objective_id, run_id, operation_id, ceiling_billionths)
                       VALUES (?, ?, ?, ?)""",
                    (
                        objective_id,
                        run.run_id,
                        operation_id,
                        delegation.price.amount.billionths,
                    ),
                )
            return run

    def begin_submission(
        self, run_id: str, operation_id: str, quote: GenerationQuote
    ) -> None:
        with self._workspace() as connection, write_transaction(connection):
            current = _progress(connection, run_id, operation_id)
            sending = current.begin_submission(quote)
            _save_evidence(connection, run_id, sending.operation)

    def reject_unsubmitted(
        self, run_id: str, operation_id: str, quote: GenerationQuote
    ) -> None:
        with self._workspace() as connection, write_transaction(connection):
            current = _progress(connection, run_id, operation_id)
            refused = current.reject_unsubmitted(quote)
            _save_evidence(connection, run_id, refused.operation)

    def get(self, run_id: str) -> ProductionRun:
        with self._workspace() as connection:
            return _read_run(connection, run_id)

    def reserve_artist(
        self, run_id: str, operation_id: str, price: RequestPrice
    ) -> ProductionRun:
        return self._reserve_work(run_id, operation_id, price, ArtistRequest())

    def reserve_listening(
        self,
        run_id: str,
        operation_id: str,
        price: RequestPrice,
        audio: AudioRevisionRef,
    ) -> ProductionRun:
        return self._reserve_work(run_id, operation_id, price, Listening(audio))

    def reserve_region_repair(
        self,
        run_id: str,
        operation_id: str,
        price: RequestPrice,
        parent: AudioRevisionRef,
    ) -> ProductionRun:
        return self._reserve_work(run_id, operation_id, price, RegionRepair(parent))

    def _reserve_work(
        self,
        run_id: str,
        operation_id: str,
        price: RequestPrice,
        work: ArtistRequest | Listening | RegionRepair,
    ) -> ProductionRun:
        reservation = Reservation(operation_id, price, work)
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
            return _song_history(connection, song)

    def outstanding_generations(self) -> tuple[GenerationProgress, ...]:
        with self._workspace() as connection:
            return tuple(_generations(connection, OUTSTANDING_GENERATION, ()))

    def claim_check(
        self, run_id: str, operation_id: str, now: float, next_check: float
    ) -> int | None:
        with self._workspace() as connection, write_transaction(connection):
            row = connection.execute(
                """UPDATE generation_requests SET check_after = ?
                   WHERE run_id = ? AND operation_id = ? AND check_after <= ?
                   RETURNING check_failures""",
                (next_check, run_id, operation_id, now),
            ).fetchone()
            return row[0] if row else None

    def schedule_check(
        self,
        run_id: str,
        operation_id: str,
        after: float,
        *,
        failures: int,
        automatic: bool,
    ) -> None:
        with self._workspace() as connection:
            connection.execute(
                """UPDATE generation_requests SET check_after = max(check_after, ?),
                       check_failures = ?, automatic_check = ?
                   WHERE run_id = ? AND operation_id = ?""",
                (after, failures, automatic, run_id, operation_id),
            )

    def pause_automatic_checks(self, run_id: str, operation_id: str) -> None:
        with self._workspace() as connection:
            connection.execute(
                """UPDATE generation_requests SET automatic_check = 0
                   WHERE run_id = ? AND operation_id = ?""",
                (run_id, operation_id),
            )

    def next_automatic_check(self, run_id: str, operation_id: str) -> float | None:
        with self._workspace() as connection:
            row = connection.execute(
                """SELECT check_after FROM generation_requests
                   WHERE run_id = ? AND operation_id = ? AND automatic_check""",
                (run_id, operation_id),
            ).fetchone()
            return row[0] if row else None

    def mark_unavailable(
        self, run_id: str, operation_id: str, result_id: str, reason: str
    ) -> None:
        loss = Recording(result_id, unavailable=reason)
        with self._workspace() as connection, write_transaction(connection):
            connection.execute(
                """UPDATE generation_results SET unavailable = ?
                   WHERE run_id = ? AND operation_id = ? AND result_id = ?
                     AND take_id IS NULL AND unavailable IS NULL""",
                (loss.unavailable, run_id, operation_id, loss.result_id),
            )

    def record_progress(
        self, run_id: str, operation_id: str, report: GenerationReport
    ) -> GenerationProgress:
        with self._workspace() as connection, write_transaction(connection):
            current = _progress(connection, run_id, operation_id)
            updated = current.advance(report)
            if current.operation != updated.operation:
                _save_evidence(connection, run_id, updated.operation)
            if current.delivery_loss != updated.delivery_loss:
                connection.execute(
                    """UPDATE generation_requests SET delivery_loss = ?
                       WHERE run_id = ? AND operation_id = ?""",
                    (updated.delivery_loss, run_id, operation_id),
                )
            elif report.delivery_loss is not None:
                connection.execute(
                    """UPDATE generation_results SET unavailable = ?
                       WHERE run_id = ? AND operation_id = ?
                         AND take_id IS NULL AND unavailable IS NULL""",
                    (report.delivery_loss, run_id, operation_id),
                )
            elif current.recordings != updated.recordings:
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
    disputed = operation.disputed_charge
    connection.execute(
        """UPDATE paid_operations
           SET status = ?, job_id = ?, charge_billionths = ?, disputed_charge_billionths = ?
           WHERE run_id = ? AND operation_id = ?""",
        (
            confirmed.status.name,
            confirmed.job_id,
            confirmed.charge.billionths if confirmed.charge is not None else None,
            disputed.billionths if disputed is not None else None,
            run_id,
            operation.reservation.operation_id,
        ),
    )


def _batch(
    connection: Connection, song: SongPassage, objective_id: str
) -> BatchAuthority:
    objective = latest_objective(connection, song)
    if objective is None or objective.objective_id != objective_id:
        raise ValueError("Reopen the current production objective.")
    rows = connection.execute(
        """SELECT op.*, request.*, delegation.ceiling_billionths, delegation.last_intervention
           FROM generation_requests AS request
           JOIN paid_operations AS op USING (run_id, operation_id)
           LEFT JOIN production_delegations AS delegation
                USING (objective_id, run_id, operation_id)
           WHERE request.objective_id = ? ORDER BY op.position""",
        (objective_id,),
    )
    first = rows.fetchone()
    if first is None:
        return BatchAuthority(objective)
    terms = GenerationQuote(
        read_request(first),
        Generation(song, first["choices"]),
        RequestPrice(
            USD(first["ceiling_billionths"]), PriceBasis(first["price_basis"])
        ),
    )
    action = first["last_intervention"]
    return BatchAuthority(
        objective,
        terms,
        (_operation(first), *map(_operation, rows)),
        BatchIntervention(action) if action is not None else None,
    )


def _admit(
    connection: Connection,
    quote: GenerationQuote,
    limits: RunLimits,
    operation_id: str,
    run_id: str | None,
    automatic_review: bool,
    objective_id: str | None,
) -> ProductionRun:
    request, work = quote.request, quote.work
    reservation = Reservation(operation_id, quote.price, work)
    preferred = read_preference(connection)
    if preferred is not None and preferred != request.generator:
        raise ValueError("The preferred generator changed. Inspect the new offer.")
    if latest_approval(connection, work.song) != request.approval:
        raise ValueError("Reopen the latest approved arrangement before generating.")
    plan = work.song.plan_revision
    linked = _linked_run_id(connection, plan)
    run = _resolve_run(connection, linked, run_id)
    if run is None:
        run = ProductionRun.create(limits)
        _add(connection, run)
    elif (run.limits.budget, run.limits.attempts_per_song) != (
        limits.budget,
        limits.attempts_per_song,
    ):
        raise ValueError("The run limits have changed. Reopen the song passage.")
    updated = _reserve(connection, run, reservation)
    if linked is None:
        connection.execute(
            "INSERT INTO plan_runs (plan_id, plan_revision, run_id) VALUES (?, ?, ?)",
            (plan.plan_id, plan.revision, run.run_id),
        )
    _insert_request(
        connection, run.run_id, operation_id, request, automatic_review, objective_id
    )
    return updated


def _insert_request(
    connection: Connection,
    run_id: str,
    operation_id: str,
    request: GenerationRequest,
    automatic_review: bool,
    objective_id: str | None,
) -> None:
    connection.execute(
        """INSERT INTO generation_requests
           (run_id, operation_id, arrangement_id, arrangement_revision,
            provider, generator, model, lyrics, prompt, settings, lead_vocal, automatic_review, objective_id)
           VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
        (
            run_id,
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
            automatic_review,
            objective_id,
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


def _song_history(
    connection: Connection, song: SongPassage
) -> tuple[GenerationProgress, ...]:
    return tuple(_generations(connection, SONG_PASSAGE_FILTER, song_passage_key(song)))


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
            first["delivery_loss"],
        )


def _add(connection: Connection, run: ProductionRun) -> None:
    connection.execute(
        """INSERT INTO production_runs
           (run_id, budget_billionths, attempts_per_song, repairs_per_take)
           VALUES (?, ?, ?, ?)""",
        (
            run.run_id,
            run.limits.budget.billionths,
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


def _linked_run_id(connection: Connection, plan: PassagePlanRevision) -> str | None:
    row = connection.execute(
        "SELECT run_id FROM plan_runs WHERE plan_id = ? AND plan_revision = ?",
        (plan.plan_id, plan.revision),
    ).fetchone()
    return row["run_id"] if row else None


def _resolve_run(
    connection: Connection, linked: str | None, run_id: str | None
) -> ProductionRun | None:
    if linked is not None:
        if run_id is not None and run_id != linked:
            raise ValueError("This passage plan already has a different run.")
        return _read_run(connection, linked)
    if run_id is None:
        return None
    run = _read_run(connection, run_id)
    if run.attempts:
        raise ValueError("This run already funded generation for another passage plan.")
    return run


def _read_run(connection: Connection, run_id: str) -> ProductionRun:
    rows = connection.execute(
        """
        SELECT r.budget_billionths, r.attempts_per_song, r.repairs_per_take, op.*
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
            USD(first["budget_billionths"]),
            first["attempts_per_song"],
            first["repairs_per_take"],
        ),
        operations,
    )


def _operation(row: Row) -> PaidOperation:
    work = _work(row)
    charge = row["charge_billionths"]
    disputed = row["disputed_charge_billionths"]
    evidence = Evidence(
        Status[row["status"]],
        row["job_id"],
        USD(charge) if charge is not None else None,
    )
    return PaidOperation(
        Reservation(
            row["operation_id"],
            RequestPrice(USD(row["price_billionths"]), PriceBasis(row["price_basis"])),
            work,
        ),
        evidence,
        USD(disputed) if disputed is not None else None,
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
           (run_id, operation_id, price_billionths, price_basis, kind, plan_id, plan_revision, edition,
            source_start, source_stop, choices, take_id, audio_revision)
           VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
        (
            run_id,
            request.operation_id,
            request.price.amount.billionths,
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
