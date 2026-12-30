"""The objective and run must both permit the same admission."""

from contextlib import nullcontext
from dataclasses import replace
from sqlite3 import Connection

import pytest

from bible_music.app.production_runs.errors import ProductionRunStorageError
from bible_music.domain.generation_progress import GenerationReport
from bible_music.domain.production_objective import (
    BatchIntervention,
    ProductionObjective,
)
from bible_music.domain.production_run import (
    Evidence,
    Generation,
    GenerationQuote,
    PriceBasis,
    RequestPrice,
    RunLimits,
    Status,
    Usage,
)
from bible_music.domain.usd import USD
from bible_music.storage_adapter.production_objectives import SqliteProductionObjectives
from bible_music.storage_adapter.production_runs import SqliteProductionRuns
from tests.fixtures.approved_song import SONG, TERMINAL, ledger_for_approval, rendered

pytestmark = [pytest.mark.component, pytest.mark.q1]
TERMS = GenerationQuote(
    rendered(), Generation(SONG, 2), RequestPrice(USD(90), PriceBasis.ESTIMATE)
)
LIMITS = RunLimits(USD(200), 6, 0)


@pytest.fixture
def batch(connection: Connection) -> tuple[SqliteProductionRuns, ProductionObjective]:
    ledger = ledger_for_approval(connection)
    objective = ProductionObjective.create(
        SONG, TERMINAL.revision, rendered().generator, 4, True
    )
    SqliteProductionObjectives(lambda: nullcontext(connection)).save_objective(
        objective
    )
    return ledger, objective


def test_the_original_ceiling_survives_a_discount_and_manual_work_is_independent(
    connection: Connection, batch: tuple[SqliteProductionRuns, ProductionObjective]
) -> None:
    ledger, objective = batch
    key = objective.objective_id
    initial, run = ledger.batch_snapshot(SONG, key)
    assert initial.terms is None and run is None
    ledger.admit(TERMS, LIMITS, "manual")
    discounted = replace(TERMS, price=replace(TERMS.price, amount=USD(20)))
    first = ledger.admit_delegated(
        discounted, LIMITS, "first", objective_id=key, delegation=TERMS
    )
    reopened = SqliteProductionRuns(lambda: nullcontext(connection))
    saved, run = reopened.batch_snapshot(SONG, key)
    assert saved.objective == objective and saved.terms == TERMS
    assert saved.usage == Usage(4, 0, 2)
    assert run == first and run.balance.available == USD(90)
    assert run.remaining_attempts(SONG) == 2
    final = reopened.admit_delegated(TERMS, LIMITS, "second", objective_id=key)
    assert final.balance.available == USD(0)
    assert reopened.batch_snapshot(SONG, key)[0].usage == Usage(4, 0, 4)


def test_two_callers_cannot_claim_the_last_pair_even_with_run_capacity(
    connection: Connection, batch: tuple[SqliteProductionRuns, ProductionObjective]
) -> None:
    ledger, objective = batch
    key = objective.objective_id
    limits = replace(LIMITS, budget=USD(300))
    run = ledger.admit_delegated(
        TERMS, limits, "one", objective_id=key, delegation=TERMS
    )
    ledger.record_progress(
        run.run_id, "one", GenerationReport(Evidence(Status.ACCEPTED), ())
    )
    other = SqliteProductionRuns(lambda: nullcontext(connection))
    for caller in ledger, other:
        caller.batch_snapshot(SONG, key)[0].require_request(TERMS)
    ledger.admit_delegated(TERMS, limits, "two", objective_id=key)
    other.begin_submission(run.run_id, "two", TERMS)
    with pytest.raises(ValueError, match="awaiting acceptance"):
        other.admit_delegated(TERMS, limits, "three", objective_id=key)
    saved, current = ledger.batch_snapshot(SONG, key)
    assert saved.usage == Usage(4, 2, 2)
    assert current.remaining_attempts(SONG) == 2
    ledger.record_progress(
        run.run_id, "two", GenerationReport(Evidence(Status.REJECTED))
    )
    other.admit_delegated(TERMS, limits, "three", objective_id=key)
    assert ledger.batch_snapshot(SONG, key)[0].usage == Usage(4, 2, 2)


def test_a_new_intention_supersedes_only_future_authority(
    connection: Connection, batch: tuple[SqliteProductionRuns, ProductionObjective]
) -> None:
    ledger, objective = batch
    key = objective.objective_id
    with pytest.raises(ValueError, match="Delegate"):
        ledger.admit_delegated(TERMS, LIMITS, "no", objective_id=key)
    run = ledger.admit_delegated(
        TERMS, LIMITS, "one", objective_id=key, delegation=TERMS
    )
    with pytest.raises(ValueError, match="already"):
        ledger.admit_delegated(
            TERMS, LIMITS, "second", objective_id=key, delegation=TERMS
        )
    successor = replace(objective, objective_id="next")
    SqliteProductionObjectives(lambda: nullcontext(connection)).save_objective(
        successor
    )
    with pytest.raises(ValueError, match="current"):
        ledger.admit_delegated(TERMS, LIMITS, "late", objective_id=key)
    ledger.begin_submission(run.run_id, "one", TERMS)
    ledger.record_progress(
        run.run_id, "one", GenerationReport(Evidence(Status.ACCEPTED), ())
    )
    new, current = ledger.batch_snapshot(SONG, "next")
    assert new.terms is None and new.usage == Usage(4, 0, 0)
    assert current.remaining_attempts(SONG) == 4
    assert current.balance.calculated == USD(90)


def test_failure_to_save_delegation_undoes_the_entire_admission(
    connection: Connection, batch: tuple[SqliteProductionRuns, ProductionObjective]
) -> None:
    ledger, objective = batch
    key = objective.objective_id
    connection.execute("""CREATE TRIGGER blocked BEFORE INSERT ON production_delegations
        BEGIN SELECT RAISE(ABORT, 'write failed'); END""")
    with pytest.raises(ProductionRunStorageError):
        ledger.admit_delegated(TERMS, LIMITS, "one", objective_id=key, delegation=TERMS)
    saved, run = ledger.batch_snapshot(SONG, key)
    assert run is None and saved.terms is None
    assert ledger.generations(SONG) == ()


def test_an_unknown_objective_cannot_admit_any_work(connection: Connection) -> None:
    ledger = ledger_for_approval(connection)
    with pytest.raises(ValueError, match="current"):
        ledger.admit_delegated(
            TERMS, LIMITS, "one", objective_id="missing", delegation=TERMS
        )
    assert ledger.run_for_plan(SONG.plan_revision) is None


def test_a_pause_wins_against_a_stale_quote_and_leaves_the_first_send_intact(
    connection: Connection, batch: tuple[SqliteProductionRuns, ProductionObjective]
) -> None:
    ledger, objective = batch
    key = objective.objective_id
    run = ledger.admit_delegated(
        TERMS, LIMITS, "one", objective_id=key, delegation=TERMS
    )
    other = SqliteProductionRuns(lambda: nullcontext(connection))
    other.batch_snapshot(SONG, key)[0].require_request(TERMS)
    paused = ledger.intervene(SONG, key, BatchIntervention.PAUSE)
    assert other.batch_snapshot(SONG, key) == (paused, run)
    with pytest.raises(ValueError, match="paused"):
        other.admit_delegated(TERMS, LIMITS, "late", objective_id=key)
    other.begin_submission(run.run_id, "one", TERMS)
    other.record_progress(
        run.run_id, "one", GenerationReport(Evidence(Status.ACCEPTED), ())
    )
    resumed = other.intervene(SONG, key, BatchIntervention.RESUME)
    assert resumed.usage == Usage(4, 2, 0)
    assert ledger.batch_snapshot(SONG, key)[0] == resumed
    ledger.admit_delegated(TERMS, LIMITS, "two", objective_id=key)


def test_a_stopped_delegation_releases_a_rejection_without_reopening_authority(
    connection: Connection, batch: tuple[SqliteProductionRuns, ProductionObjective]
) -> None:
    ledger, objective = batch
    key = objective.objective_id
    with pytest.raises(ValueError, match="unavailable"):
        ledger.intervene(SONG, key, BatchIntervention.STOP)
    run = ledger.admit_delegated(
        TERMS, LIMITS, "one", objective_id=key, delegation=TERMS
    )
    ledger.intervene(SONG, key, BatchIntervention.STOP)
    ledger.record_progress(
        run.run_id, "one", GenerationReport(Evidence(Status.REJECTED))
    )
    saved, current = ledger.batch_snapshot(SONG, key)
    assert saved.stopped and saved.usage == Usage(4, 0, 0)
    assert current.balance.available == USD(200)
    with pytest.raises(ValueError, match="unavailable"):
        ledger.intervene(SONG, key, BatchIntervention.RESUME)
    with pytest.raises(ValueError, match="stopped"):
        ledger.admit_delegated(TERMS, LIMITS, "late", objective_id=key)
    successor = replace(objective, objective_id="next")
    SqliteProductionObjectives(lambda: nullcontext(connection)).save_objective(
        successor
    )
    ledger.admit_delegated(TERMS, LIMITS, "new", objective_id="next", delegation=TERMS)
    for wrong_id in (key, "unknown"):
        with pytest.raises(ValueError, match="current"):
            ledger.intervene(SONG, wrong_id, BatchIntervention.STOP)
    ledger.batch_snapshot(SONG, "next")[0].require_request(TERMS)
