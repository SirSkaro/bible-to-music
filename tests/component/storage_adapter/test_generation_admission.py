"""Admission binds the plan, approval, generator and limits before a single send."""

from contextlib import nullcontext
from dataclasses import replace
from sqlite3 import Connection

import pytest

from bible_music.app.production_runs.errors import ProductionRunStorageError
from bible_music.domain.generation_progress import GenerationReport
from bible_music.domain.production_run import (
    Evidence,
    Generation,
    GenerationQuote,
    PriceBasis,
    ProductionRun,
    RequestPrice,
    RunLimits,
    Status,
)
from bible_music.domain.scripture import PassagePlanRevision
from bible_music.domain.usd import USD
from bible_music.storage_adapter.preferences import SqlitePreferences
from bible_music.storage_adapter.production_runs import SqliteProductionRuns
from tests.fixtures.approved_song import (
    SONG,
    TERMINAL,
    ledger_for_approval,
    planned_song,
    rendered,
)
from tests.fixtures.money import dollars

pytestmark = [pytest.mark.component, pytest.mark.q1]


@pytest.mark.parametrize(
    "refusal", ["missing approval", "stale approval", "full workspace"]
)
def test_refusal_leaves_the_plan_free_to_start_its_first_run(
    connection: Connection, refusal: str
) -> None:
    store = planned_song(connection)
    ledger = SqliteProductionRuns(lambda: nullcontext(connection))
    request = rendered()
    reason = "latest approved"
    if refusal != "missing approval":
        store.save_arrangement(TERMINAL)
    if refusal == "stale approval":
        request = replace(
            request, approval=replace(TERMINAL.revision, revision="stale")
        )
    if refusal == "full workspace":
        connection.execute("UPDATE workspace_recording_limit SET limit_bytes = 0")
        reason = "recording limit"
    quote = GenerationQuote(request, Generation(SONG, 1), RequestPrice(USD(0)))
    with pytest.raises(ValueError, match=reason):
        ledger.admit(quote, RunLimits(USD(0), 2, 0), "one")
    assert ledger.run_for_plan(SONG.plan_revision) is None


def test_first_admission_uses_the_run_that_paid_for_planning(
    connection: Connection,
) -> None:
    store = planned_song(connection)
    ledger = SqliteProductionRuns(lambda: nullcontext(connection))
    run = ProductionRun.create(RunLimits(dollars("10"), 6, 1))
    ledger.add(run)
    for operation, amount in (("planning", "6"), ("arranging", "1")):
        ledger.reserve_artist(run.run_id, operation, RequestPrice(dollars(amount)))
    ledger.record(run.run_id, "planning", Evidence(Status.SETTLED, charge=dollars("6")))
    store.save_arrangement(TERMINAL)
    assert ledger.run_for_plan(
        plan=SONG.plan_revision, run_id=run.run_id
    ) == ledger.get(run.run_id)
    assert ledger.run_for_plan(SONG.plan_revision) is None
    limits = RunLimits(dollars("10"), 6, 0)
    quote = GenerationQuote(
        rendered(), Generation(SONG, 2), RequestPrice(dollars("3.01"))
    )
    with pytest.raises(ValueError, match="budget"):
        ledger.admit(quote, limits, "pair", run_id=run.run_id)
    assert ledger.run_for_plan(SONG.plan_revision) is None
    assert ledger.get(run.run_id).balance.available == dollars("3")

    exact = replace(quote, price=RequestPrice(dollars("3")))
    held = ledger.admit(exact, limits, operation_id="pair", run_id=run.run_id)
    assert held.run_id == run.run_id and held.limits == run.limits
    balance = held.balance
    assert (balance.spent, balance.reserved, balance.available) == (
        dollars("6"),
        dollars("4"),
        USD(0),
    )
    assert ledger.run_for_plan(SONG.plan_revision) == held
    assert ledger.progress(run.run_id, "pair").request == quote.request


def test_a_run_that_has_already_generated_cannot_fund_another_plan(
    connection: Connection,
) -> None:
    ledger = ledger_for_approval(connection)
    quote = GenerationQuote(rendered(), Generation(SONG, 1), RequestPrice(USD(0)))
    run = ledger.admit(quote, RunLimits(USD(0), 2, 0), "first")
    other = PassagePlanRevision("plan", "3")
    with pytest.raises(ValueError, match="another passage plan"):
        ledger.run_for_plan(other, run_id=run.run_id)


def test_an_unknown_run_cannot_silently_start_a_new_budget(
    connection: Connection,
) -> None:
    ledger = ledger_for_approval(connection)
    quote = GenerationQuote(
        rendered(), Generation(SONG, 1), RequestPrice(dollars("0.50"))
    )
    with pytest.raises(KeyError, match="unknown"):
        ledger.admit(quote, RunLimits(dollars("0.50"), 1, 0), "first", run_id="unknown")
    assert ledger.run_for_plan(SONG.plan_revision) is None


def test_a_plan_cannot_switch_budgets_even_when_the_limits_match(
    connection: Connection,
) -> None:
    ledger = ledger_for_approval(connection)
    limits = RunLimits(dollars("1"), 2, 0)
    # A run ID establishes identity regardless of how the IDs sort.
    lower, chosen, higher = sorted(
        (ProductionRun.create(limits) for _ in range(3)), key=lambda run: run.run_id
    )
    for run in (lower, chosen, higher):
        ledger.add(run)
    quote = GenerationQuote(
        rendered(), Generation(SONG, 1), RequestPrice(dollars("0.50"))
    )
    original = ledger.admit(quote, limits, "first", run_id=chosen.run_id)
    for other in (lower, higher):
        with pytest.raises(ValueError, match="different run"):
            ledger.admit(quote, limits, "second", run_id=other.run_id)
        assert ledger.get(other.run_id) == other
    assert ledger.get(original.run_id) == original
    resumed = ledger.admit(quote, limits, "second", run_id=original.run_id)
    assert resumed.run_id == original.run_id and resumed.balance.available == USD(0)


def test_reopening_the_run_cannot_reset_limits_or_resubmit_the_same_operation(
    connection: Connection,
) -> None:
    ledger = ledger_for_approval(connection)
    work = Generation(SONG, 1)
    limits = RunLimits(USD(0), 2, 0)
    quote = GenerationQuote(rendered(), work, RequestPrice(USD(0)))
    original = ledger.admit(quote, limits, "one")
    with pytest.raises(ValueError, match="already recorded"):
        ledger.admit(quote, limits, "one")
    for changed_limit in (1, 3):
        with pytest.raises(ValueError, match="limits"):
            ledger.admit(quote, replace(limits, attempts_per_song=changed_limit), "two")
    resumed = ledger.admit(quote, limits, "two")
    assert resumed.run_id == original.run_id
    assert resumed.attempts[SONG].held == 2


def test_admission_saves_the_rendered_request_before_a_recording_exists(
    connection: Connection,
) -> None:
    third = replace(TERMINAL, revision=replace(TERMINAL.revision, revision="3"))
    ledger = ledger_for_approval(connection, third)
    request = replace(rendered(third), lead_vocal="alto")
    run = ledger.admit(
        GenerationQuote(request, Generation(SONG, 1), RequestPrice(USD(0))),
        RunLimits(USD(0), 2, 0),
        "one",
    )
    assert ledger.progress(run.run_id, "one").request == request
    assert not connection.in_transaction
    row = connection.execute(
        """
        SELECT arrangement_id, arrangement_revision, provider, generator, model, lyrics, prompt, settings
        FROM generation_requests WHERE run_id = ? AND operation_id = 'one'
    """,
        (run.run_id,),
    ).fetchone()
    assert tuple(row) == (
        third.revision.arrangement_id,
        "3",
        "service",
        "Studio",
        "v2",
        "[Verse]\nRemember these\n[Chorus]\nwords.",
        "  Gently,\nthen quietly.  ",
        "Voices · lead and choir",
    )
    assert run.operation("one").reservation.work == Generation(SONG, 1)


@pytest.mark.parametrize("started", [False, True], ids=["new run", "after planning"])
def test_request_persistence_failure_rolls_back_the_first_reservation(
    started: bool,
    connection: Connection,
) -> None:
    ledger = ledger_for_approval(connection)
    limits = RunLimits(dollars("1"), 1, 0)
    run_id = None
    if started:
        run = ProductionRun.create(limits)
        ledger.add(run)
        run_id = run.run_id
        planning = ledger.reserve_artist(
            run_id, "planning", RequestPrice(dollars("0.30"))
        )
    quote = GenerationQuote(
        rendered(), Generation(SONG, 1), RequestPrice(dollars("0.70"))
    )
    connection.execute("""
        CREATE TRIGGER reject_request BEFORE INSERT ON generation_requests
        BEGIN SELECT RAISE(ABORT, 'Cannot save generation request'); END
    """)
    with pytest.raises(ProductionRunStorageError):
        ledger.admit(quote, limits, "one", run_id=run_id)
    assert ledger.run_for_plan(SONG.plan_revision) is None
    if run_id is not None:
        assert ledger.get(run_id) == planning
    connection.execute("DROP TRIGGER reject_request")
    held = ledger.admit(quote, limits, "one", run_id=run_id)
    assert ledger.progress(held.run_id, "one").operation == held.operation("one")


def test_preference_changed_during_preparation_prevents_admission(
    connection: Connection,
) -> None:
    ledger = ledger_for_approval(connection)
    preferences = SqlitePreferences(lambda: nullcontext(connection))
    request = rendered()
    different = replace(request.generator, model="v3")
    preferences.save_preference(different)
    work = Generation(SONG, 2)
    limits = RunLimits(dollars("0.09"), 2, 0)
    with pytest.raises(ValueError, match="generator"):
        ledger.admit(
            GenerationQuote(request, work, RequestPrice(dollars("0.09"))), limits, "one"
        )
    assert ledger.run_for_plan(SONG.plan_revision) is None
    preferences.save_preference(request.generator)
    run = ledger.admit(
        GenerationQuote(request, work, RequestPrice(dollars("0.09"))), limits, "one"
    )
    assert run.balance.reserved == dollars("0.09") and run.attempts[SONG].held == 2


def test_paid_admission_rechecks_budget_slots_and_recording_room_together(
    connection: Connection,
) -> None:
    ledger = ledger_for_approval(connection)
    limits = RunLimits(dollars("0.134"), 4, 0)
    quote = GenerationQuote(
        rendered(), Generation(SONG, 2), RequestPrice(dollars("0.09"))
    )
    run = ledger.admit(quote, limits, "pair")
    ledger.record_progress(
        run.run_id,
        "pair",
        GenerationReport(Evidence(Status.SETTLED, charge=dollars("0.045")), ()),
    )
    with pytest.raises(ValueError, match="budget"):
        ledger.admit(quote, limits, "next")
    with pytest.raises(ValueError, match="limits"):
        ledger.admit(quote, replace(limits, budget=dollars("0.135")), "next")
    cheaper = replace(quote, price=RequestPrice(dollars("0.089")))
    connection.execute("UPDATE workspace_recording_limit SET limit_bytes = 0")
    with pytest.raises(ValueError, match="recording limit"):
        ledger.admit(cheaper, limits, "next")
    unchanged = ledger.get(run.run_id)
    assert (
        unchanged.balance.available == dollars("0.089")
        and unchanged.remaining_attempts(SONG) == 2
    )
    connection.execute("UPDATE workspace_recording_limit SET limit_bytes = NULL")
    all_held = ledger.admit(cheaper, limits, "next")
    balance = all_held.balance
    assert balance.available == USD(0)
    assert all_held.remaining_attempts(SONG) == 0
    assert (balance.spent, balance.reserved) == (dollars("0.045"), dollars("0.089"))


def test_only_the_exact_admitted_pair_can_begin_submission_once_across_reopening(
    connection: Connection,
) -> None:
    ledger = ledger_for_approval(connection)
    quote = GenerationQuote(
        rendered(), Generation(SONG, 2), RequestPrice(USD(90_000_000))
    )
    limits = RunLimits(USD(180_000_000), 4, 0)
    run = ledger.admit(quote, limits, "pair")
    ledger.admit(quote, limits, "other")
    reopened = SqliteProductionRuns(lambda: nullcontext(connection))
    for changed in (
        replace(quote, price=RequestPrice(USD(90_000_001))),
        replace(quote, price=RequestPrice(USD(90_000_000), PriceBasis.ESTIMATE)),
        replace(quote, work=Generation(SONG, 1)),
        replace(quote, request=replace(quote.request, lyrics="Other words")),
    ):
        with pytest.raises(ValueError, match="quote"):
            reopened.begin_submission(run.run_id, "pair", changed)
    assert reopened.progress(run.run_id, "pair").operation.evidence == Evidence(
        Status.RESERVED
    )
    reopened.begin_submission(run.run_id, "pair", quote)
    assert reopened.progress(run.run_id, "other").operation.evidence == Evidence(
        Status.RESERVED
    )
    pending = reopened.progress(run.run_id, "pair")
    assert pending.operation.evidence == Evidence(Status.UNCERTAIN)
    assert pending.request == quote.request and pending.outstanding
    with pytest.raises(ValueError, match="fresh reservation"):
        reopened.begin_submission(run.run_id, "pair", quote)
    assert reopened.progress(run.run_id, "pair") == pending
    assert reopened.get(run.run_id).balance.reserved == USD(180_000_000)
    assert reopened.get(run.run_id).attempts[SONG].held == 4
