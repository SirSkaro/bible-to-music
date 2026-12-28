"""Reports apply to the latest evidence for one admitted request."""

from contextlib import nullcontext
from sqlite3 import Connection

import pytest

from bible_music.app.production_runs.errors import ProductionRunStorageError
from bible_music.domain.arrangement import ArrangementRevision
from bible_music.domain.generation_progress import GenerationReport, Recording
from bible_music.domain.generation_request import GenerationRequest, GeneratorIdentity
from bible_music.domain.production_run import (
    Evidence,
    Generation,
    GenerationQuote,
    RequestPrice,
    RunLimits,
    Status,
)
from bible_music.domain.scripture import (
    PassagePlanRevision,
    ScriptureRange,
    SongPassage,
)
from bible_music.domain.usd import USD
from bible_music.storage_adapter.production_runs import SqliteProductionRuns
from bible_music.storage_adapter.sqlite import initialize_schema
from tests.fixtures.money import dollars
from tests.fixtures.verse import seed_verse_arrangement

pytestmark = [pytest.mark.component, pytest.mark.q1]

SONG = SongPassage(PassagePlanRevision("plan", "1"), ScriptureRange("edition", 0, 1))
REQUEST = GenerationRequest(
    ArrangementRevision("approved", "1"),
    GeneratorIdentity("service", "Studio"),
    "[Verse]\nSing.",
    None,
    "Solo",
)
JOB = Evidence(Status.ACCEPTED, "job")
QUOTE = GenerationQuote(REQUEST, Generation(SONG, 2), RequestPrice(dollars("3")))
LIMITS = RunLimits(dollars("3"), 2, 0)


@pytest.fixture
def ledger(connection: Connection) -> SqliteProductionRuns:
    initialize_schema(connection)
    connection.executescript("""
        INSERT INTO passage_plans VALUES
            ('plan', '1', 'edition', 'Song 1:1', 0, 1, 'SENTENCE', 0,
             'Studio edition', '1 Sing.', '[["Sing.", "Song 1:1", "SENTENCE", true]]');
        INSERT INTO planned_song_passages VALUES ('plan', '1', 0, 1, 'SENTENCE', 1, 0);
    """)
    seed_verse_arrangement(connection, REQUEST.approval, SONG, ("Sing.",))
    connection.execute("INSERT INTO approved_arrangements VALUES (1, 'approved', '1')")
    return SqliteProductionRuns(lambda: nullcontext(connection))


@pytest.fixture
def pair(ledger: SqliteProductionRuns) -> tuple[str, str]:
    run = ledger.admit(QUOTE, LIMITS, "pair")
    key = run.run_id, "pair"
    ledger.record_progress(*key, GenerationReport(JOB))
    return key


def test_losing_access_first_releases_the_pair_and_rules_out_a_later_send(
    ledger: SqliteProductionRuns,
) -> None:
    run = ledger.admit(QUOTE, LIMITS, "pair")
    ledger.reject_unsubmitted(run.run_id, "pair", QUOTE)
    with pytest.raises(ValueError, match="fresh reservation"):
        ledger.begin_submission(run.run_id, "pair", QUOTE)
    refused = ledger.get(run.run_id)
    assert refused.balance.reserved == USD(0)
    assert refused.attempts[SONG].remaining == 2
    assert refused.operation("pair").evidence == Evidence(Status.REJECTED)


def test_losing_access_after_a_competing_send_cannot_release_the_pair(
    ledger: SqliteProductionRuns, connection: Connection
) -> None:
    run = ledger.admit(QUOTE, LIMITS, "pair")
    competitor = SqliteProductionRuns(lambda: nullcontext(connection))
    competitor.begin_submission(run.run_id, "pair", QUOTE)
    with pytest.raises(ValueError, match="fresh reservation"):
        ledger.reject_unsubmitted(run.run_id, "pair", QUOTE)
    pending = competitor.get(run.run_id)
    assert pending.balance.reserved == dollars("3")
    assert pending.attempts[SONG].held == 2
    assert pending.operation("pair").evidence == Evidence(Status.UNCERTAIN)


def test_reading_an_unfunded_song_leaves_the_plan_unlinked(
    ledger: SqliteProductionRuns,
) -> None:
    assert ledger.generation_snapshot(SONG) == (None, ())
    assert ledger.run_for_plan(SONG.plan_revision) is None


def test_the_editor_reads_the_run_and_song_history_in_one_short_snapshot(
    connection: Connection, ledger: SqliteProductionRuns, pair: tuple[str, str]
) -> None:
    observed: list[bool] = []

    def observe_read(statement: str) -> None:
        if statement.lstrip().startswith("SELECT"):
            observed.append(connection.in_transaction)

    connection.set_trace_callback(observe_read)
    run, history = ledger.generation_snapshot(SONG)
    connection.set_trace_callback(None)

    assert observed and all(observed)
    assert not connection.in_transaction
    assert run == ledger.get(pair[0])
    assert history == (ledger.progress(*pair),)


def test_an_overlapping_report_cannot_replace_a_debit_or_block_the_final_set(
    connection: Connection, ledger: SqliteProductionRuns, pair: tuple[str, str]
) -> None:
    recovery = SqliteProductionRuns(lambda: nullcontext(connection))
    assert recovery.progress(*pair).operation.evidence == JOB
    report = GenerationReport(Evidence(Status.SETTLED, "job", USD(0)), ("b", "a"))
    ledger.record(*pair, Evidence(Status.SETTLED, charge=dollars("1.75")))

    results = recovery.record_progress(*pair, report)
    assert results.recordings == (Recording("b"), Recording("a"))
    assert results.operation.evidence == Evidence(
        Status.SETTLED, "job", dollars("1.75")
    )
    assert results.operation.disputed_charge == USD(0)
    assert ledger.generations(SONG) == (results,)
    run = ledger.get(pair[0])
    assert run.operation("pair") == results.operation
    assert run.balance.spent == dollars("1.75")
    assert run.remaining_attempts(SONG) == 0


def test_a_blank_loss_reason_cannot_hide_a_pending_result(
    ledger: SqliteProductionRuns, pair: tuple[str, str]
) -> None:
    ledger.record_progress(*pair, GenerationReport(None, ("a",)))
    with pytest.raises(ValueError, match="reason"):
        ledger.mark_unavailable(*pair, "a", "\t\n")
    assert ledger.progress(*pair).pending == ("a",)


@pytest.mark.parametrize(
    "charge, spent",
    [(dollars("1.75"), dollars("1.75")), (dollars("3.001"), dollars("3"))],
    ids=["valid", "disputed"],
)
def test_a_failed_result_write_rolls_back_all_new_evidence(
    connection: Connection,
    ledger: SqliteProductionRuns,
    pair: tuple[str, str],
    charge: USD,
    spent: USD,
) -> None:
    known = ledger.progress(*pair)
    assert known.request == REQUEST
    assert known.recordings is None
    connection.execute("""
        CREATE TEMP TRIGGER interrupt_second BEFORE INSERT ON generation_results
        WHEN NEW.result_id = 'b' BEGIN SELECT RAISE(ABORT, 'disk full'); END
    """)
    finished = GenerationReport(Evidence(Status.SETTLED, "job", charge), ("a", "b"))
    with pytest.raises(ProductionRunStorageError):
        ledger.record_progress(*pair, finished)
    assert ledger.progress(*pair) == known
    assert ledger.get(pair[0]).balance.calculated == dollars("3")
    connection.execute("DROP TRIGGER interrupt_second")
    assert ledger.record_progress(*pair, finished).pending == ("a", "b")
    assert ledger.get(pair[0]).balance.spent == spent


def test_a_changed_set_cannot_amend_the_ledger_in_the_same_report(
    ledger: SqliteProductionRuns, pair: tuple[str, str]
) -> None:
    known = ledger.record_progress(*pair, GenerationReport(None, ("a", "b")))
    changed = GenerationReport(
        Evidence(Status.SETTLED, "job", dollars("0.075")), ("a", "c")
    )
    with pytest.raises(ValueError, match="result"):
        ledger.record_progress(*pair, changed)
    assert ledger.progress(*pair) == known
    assert ledger.get(pair[0]).balance.calculated == dollars("3")


def test_replaying_a_report_needs_no_writes_and_preserves_each_recording(
    connection: Connection, ledger: SqliteProductionRuns, pair: tuple[str, str]
) -> None:
    receipt = Evidence(Status.SETTLED, "job", dollars("1.75"))
    ledger.record_progress(*pair, GenerationReport(receipt, ("b", "a")))
    ledger.mark_unavailable(*pair, "b", "Expired")
    known = ledger.progress(*pair)
    assert known.recordings == (Recording("b", unavailable="Expired"), Recording("a"))
    connection.execute("""
        CREATE TEMP TRIGGER protect_evidence BEFORE UPDATE ON paid_operations
        BEGIN SELECT RAISE(ABORT, 'unnecessary evidence update'); END
    """)
    repeated = GenerationReport(Evidence(Status.ACCEPTED, "job"), ("a", "b", "a"))
    assert ledger.record_progress(*pair, repeated) == known
    assert ledger.progress(*pair) == known


def test_a_known_job_and_results_survive_separately_from_retrieval(
    ledger: SqliteProductionRuns, connection: Connection, pair: tuple[str, str]
) -> None:
    key = pair
    assert ledger.progress(*key).request == REQUEST
    reopened = SqliteProductionRuns(lambda: nullcontext(connection))
    job = reopened.progress(*key)
    assert job.recordings is None
    assert job.operation.evidence == Evidence(Status.ACCEPTED, "job")
    assert job.operation.calculated == dollars("3")

    report = GenerationReport(
        Evidence(Status.SETTLED, charge=dollars("1.75")), ("b", "a")
    )
    response = reopened.record_progress(*key, report)
    assert response.recordings == (Recording("b"), Recording("a"))
    assert ledger.generations(SONG) == (response,)
    assert ledger.get(key[0]).balance.spent == dollars("1.75")
    assert response.operation.evidence == Evidence(
        Status.SETTLED, "job", dollars("1.75")
    )
    assert ledger.progress(*key) == response
    assert ledger.record_progress(*key, report) == response

    ledger.mark_unavailable(*key, "b", "Download expired.")
    assert ledger.progress(*key).pending == ("a",)
    ledger.mark_unavailable(*key, "a", "Provider removed it.")
    assert ledger.progress(*key).recordings == (
        Recording("b", unavailable="Download expired."),
        Recording("a", unavailable="Provider removed it."),
    )


def test_only_one_caller_can_claim_the_next_check_at_the_first_eligible_instant(
    ledger: SqliteProductionRuns, pair: tuple[str, str]
) -> None:
    assert ledger.claim_check(*pair, 100, 102) == 0
    assert ledger.claim_check(*pair, 100, 102) is None
    assert ledger.claim_check(*pair, 101.999, 103.999) is None
    assert ledger.claim_check(*pair, 102, 104) == 0


def test_backoff_and_attention_survive_the_check_without_moving_its_deadline_earlier(
    ledger: SqliteProductionRuns, pair: tuple[str, str]
) -> None:
    assert ledger.next_automatic_check(*pair) == 0
    assert ledger.claim_check(*pair, 100, 102) == 0
    ledger.schedule_check(*pair, 107, failures=1, automatic=True)
    assert ledger.next_automatic_check(*pair) == 107
    assert ledger.claim_check(*pair, 106, 108) is None
    assert ledger.claim_check(*pair, 107, 109) == 1

    ledger.schedule_check(*pair, 107, failures=0, automatic=False)
    assert ledger.next_automatic_check(*pair) is None
    assert ledger.claim_check(*pair, 108, 110) is None
    assert ledger.claim_check(*pair, 109, 111) == 0
    ledger.schedule_check(*pair, 109, failures=0, automatic=True)
    assert ledger.next_automatic_check(*pair) == 111


def test_permanent_loss_survives_reopening_without_a_final_set(
    ledger: SqliteProductionRuns, pair: tuple[str, str]
) -> None:
    loss = GenerationReport(None, delivery_loss="Prediction deleted.")
    closed = ledger.record_progress(*pair, loss)
    assert closed.recordings is None
    assert closed.delivery_loss == "Prediction deleted."
    assert ledger.progress(*pair) == closed
    assert ledger.generations(SONG) == (closed,)
    assert ledger.record_progress(*pair, loss) == closed


def test_a_late_deletion_retires_only_pending_results_in_the_saved_order(
    ledger: SqliteProductionRuns, pair: tuple[str, str]
) -> None:
    ledger.record_progress(*pair, GenerationReport(None, ("b", "a")))
    ledger.mark_unavailable(*pair, "b", "Earlier loss.")
    closed = ledger.record_progress(
        *pair, GenerationReport(None, delivery_loss="Deleted.")
    )
    assert ledger.progress(*pair) == closed
    assert closed.recordings == (
        Recording("b", unavailable="Earlier loss."),
        Recording("a", unavailable="Deleted."),
    )


def test_workspace_recovery_reads_whole_unfinished_requests_only(
    ledger: SqliteProductionRuns, pair: tuple[str, str]
) -> None:
    assert ledger.outstanding_generations() == (ledger.progress(*pair),)
    ledger.record_progress(*pair, GenerationReport(None, ("first", "second")))
    ledger.mark_unavailable(*pair, "first", "Retired")
    assert ledger.outstanding_generations() == (ledger.progress(*pair),)
    ledger.mark_unavailable(*pair, "second", "Lost")
    assert ledger.outstanding_generations() == ()


def test_a_local_pause_preserves_the_provider_deadline_for_manual_recovery(
    ledger: SqliteProductionRuns, pair: tuple[str, str]
) -> None:
    ledger.schedule_check(*pair, 107, failures=2, automatic=True)
    ledger.pause_automatic_checks(*pair)
    assert ledger.next_automatic_check(*pair) is None
    assert ledger.claim_check(*pair, 106, 108) is None
    assert ledger.claim_check(*pair, 107, 109) == 2
