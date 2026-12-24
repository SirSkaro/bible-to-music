from contextlib import nullcontext
from sqlite3 import Connection

import pytest

from bible_music.app.production_runs.errors import ProductionRunStorageError
from bible_music.domain.production_run import (
    ArtistRequest,
    Evidence,
    Generation,
    Listening,
    PriceBasis,
    ProductionRun,
    RegionRepair,
    RequestPrice,
    Reservation,
    RunLimits,
    Status,
)
from bible_music.domain.recording_storage import (
    RecordingLimit,
    WorkspaceRecordingStorage,
)
from bible_music.domain.scripture import (
    PassagePlanRevision,
    ScriptureRange,
    SongPassage,
)
from bible_music.domain.take import AudioRevisionRef
from bible_music.domain.usd import USD
from bible_music.storage_adapter.production_runs import SqliteProductionRuns
from bible_music.storage_adapter.sqlite import initialize_schema

pytestmark = [pytest.mark.component, pytest.mark.q1]

SONG = SongPassage(PassagePlanRevision("test", "2"), ScriptureRange("edition", 3, 9))
PAIR = Reservation("pair", RequestPrice(USD(300)), Generation(SONG, 2))


@pytest.fixture
def store(connection: Connection) -> SqliteProductionRuns:
    initialize_schema(connection)
    return SqliteProductionRuns(lambda: nullcontext(connection))


def test_reopen_the_exact_reservation_under_the_original_limits(
    store: SqliteProductionRuns,
) -> None:
    run = ProductionRun.create(RunLimits(USD(1_000), 6, 1))
    store.add(run)
    assert store.get(run.run_id) == run
    held = store.reserve(run.run_id, PAIR)
    assert held.operations[0].reservation == PAIR
    assert store.get(run.run_id) == held
    with pytest.raises(ValueError, match="already"):
        store.reserve(run.run_id, PAIR)
    assert store.get(run.run_id) == held


def test_only_the_named_operation_in_the_named_run_is_settled(
    store: SqliteProductionRuns,
) -> None:
    run = ProductionRun.create(RunLimits(USD(1_000), 6, 1))
    other = ProductionRun.create(run.limits)
    store.add(run)
    store.add(other)
    unaffected = store.reserve(other.run_id, PAIR)
    store.reserve(run.run_id, PAIR)
    store.reserve(
        run.run_id, Reservation("solo", RequestPrice(USD(150)), Generation(SONG, 1))
    )
    store.record(run.run_id, "pair", Evidence(Status.ACCEPTED, "job-5"))
    accepted = store.get(run.run_id)
    assert accepted.operation("pair").evidence == Evidence(Status.ACCEPTED, "job-5")
    settled = store.record(
        run.run_id, "pair", Evidence(Status.SETTLED, charge=USD(200))
    )
    assert store.get(run.run_id) == settled
    assert (settled.spent, settled.reserved) == (USD(200), USD(150))
    assert settled.operation("pair").evidence == Evidence(
        Status.SETTLED, "job-5", USD(200)
    )
    assert store.get(other.run_id) == unaffected


def test_recover_all_paid_work_at_the_workspace_recording_limit(
    store: SqliteProductionRuns, connection: Connection
) -> None:
    connection.execute("UPDATE workspace_recording_limit SET limit_bytes = 0")
    run = ProductionRun.create(RunLimits(USD(1_000), 6, 1))
    store.add(run)
    with pytest.raises(ValueError, match="recording limit"):
        store.reserve(run.run_id, PAIR)
    audio = AudioRevisionRef("take", "original")
    reservations = (
        Reservation("proposal", RequestPrice(USD(100)), ArtistRequest()),
        Reservation("listen", RequestPrice(USD(150)), Listening(audio)),
        Reservation("repair", RequestPrice(USD(200)), RegionRepair(audio)),
    )
    for reservation in reservations:
        store.reserve(run.run_id, reservation)
    pending = store.record(run.run_id, "repair", Evidence(Status.UNCERTAIN))
    assert tuple(op.reservation for op in pending.operations) == reservations
    assert store.get(run.run_id) == pending
    released = store.record(run.run_id, "repair", Evidence(Status.REJECTED))
    assert released.reserved == USD(250)
    assert released.repairs["take"].remaining == 1
    assert released.attempts == {}
    assert store.get(run.run_id) == released


def test_new_runs_cannot_silently_drop_existing_reservations(
    store: SqliteProductionRuns,
) -> None:
    run = ProductionRun.create(RunLimits(USD(1_000), 6, 1))
    used = run.reserve(PAIR, WorkspaceRecordingStorage(RecordingLimit(None), 0, ()))
    with pytest.raises(ValueError, match="empty"):
        store.add(used)
    with pytest.raises(KeyError):
        store.get(run.run_id)


def test_failed_commit_grants_nothing_and_a_retry_has_the_original_capacity(
    connection: Connection, store: SqliteProductionRuns
) -> None:
    run = ProductionRun.create(RunLimits(USD(300), 2, 0))
    store.add(run)
    connection.execute("""CREATE TRIGGER abort_write AFTER INSERT ON paid_operations
                          BEGIN SELECT RAISE(FAIL, 'simulated write failure'); END""")
    with pytest.raises(ProductionRunStorageError):
        store.reserve(run.run_id, PAIR)
    assert store.get(run.run_id) == run
    connection.execute("DROP TRIGGER abort_write")
    assert store.reserve(run.run_id, PAIR).available == USD(0)


def test_recover_known_job_and_calculated_expenditure_from_an_independently_seeded_ledger(
    connection: Connection, store: SqliteProductionRuns
) -> None:
    connection.executescript("""
        INSERT INTO production_runs VALUES ('session', 850, 6, 2);
        INSERT INTO paid_operations (
            run_id, operation_id, price_billionths, price_basis, kind, status, job_id, plan_id,
            plan_revision, edition, source_start, source_stop, choices
        ) VALUES (
            'session', 'pair', 300, 'maximum', 'generation', 'ACCEPTED', 'external-job',
            'test', '2', 'edition', 3, 9, 2
        );
        INSERT INTO paid_operations (
            run_id, operation_id, price_billionths, price_basis, kind, status, charge_billionths
        ) VALUES ('session', 'brief', 150, 'maximum', 'artist', 'SETTLED', 80);
        INSERT INTO paid_operations (
            run_id, operation_id, price_billionths, price_basis, kind, status, take_id, audio_revision
        ) VALUES ('session', 'edit', 200, 'maximum', 'region_repair', 'UNCERTAIN', 'take-2', 'revision-3');
        """)
    run = store.get("session")
    assert run.limits == RunLimits(USD(850), 6, 2)
    generation, brief, repair = run.operations
    assert generation.reservation == PAIR
    assert generation.evidence == Evidence(Status.ACCEPTED, "external-job")
    assert brief.reservation == Reservation(
        "brief", RequestPrice(USD(150)), ArtistRequest()
    )
    assert brief.evidence == Evidence(Status.SETTLED, charge=USD(80))
    assert repair.reservation == Reservation(
        "edit",
        RequestPrice(USD(200)),
        RegionRepair(AudioRevisionRef("take-2", "revision-3")),
    )
    assert repair.evidence == Evidence(Status.UNCERTAIN)
    assert run.available == USD(270)
    assert run.attempts[SONG].remaining == 4
    assert run.repairs["take-2"].remaining == 1


def test_a_later_receipt_does_not_reprice_the_original_estimate(
    store: SqliteProductionRuns, connection: Connection
) -> None:
    run = ProductionRun.create(RunLimits(USD(50), 1, 0))
    store.add(run)
    estimate = RequestPrice(USD(45), PriceBasis.ESTIMATE)
    reservation = Reservation("one", estimate, Generation(SONG, 1))
    store.reserve(run.run_id, reservation)
    store.record(run.run_id, "one", Evidence(Status.ACCEPTED, "job"))
    reopened = SqliteProductionRuns(lambda: nullcontext(connection))
    accepted = reopened.get(run.run_id)
    assert accepted.calculated == USD(45) and accepted.available == USD(5)
    reopened.record(run.run_id, "one", Evidence(Status.SETTLED, charge=USD(51)))
    final = store.get(run.run_id)
    assert final.operation("one").reservation == reservation
    assert final.spent == USD(51) and final.overrun == USD(1)
    assert final.calculated == final.available == USD(0)


def test_the_largest_storable_amount_survives_reopening_without_rounding(
    store: SqliteProductionRuns, connection: Connection
) -> None:
    largest = USD(9_223_372_036_854_775_807)
    run = ProductionRun.create(RunLimits(largest, 1, 0))
    store.add(run)
    price = RequestPrice(largest, PriceBasis.ESTIMATE)
    held = store.reserve(run.run_id, Reservation("solo", price, Generation(SONG, 1)))
    reopened = SqliteProductionRuns(lambda: nullcontext(connection))
    assert reopened.get(run.run_id) == held
    too_much = USD(9_223_372_036_854_775_808)
    with pytest.raises(ProductionRunStorageError):
        reopened.record(run.run_id, "solo", Evidence(Status.SETTLED, charge=too_much))
    assert store.get(run.run_id) == held
    receipt = Evidence(Status.SETTLED, charge=largest)
    settled = reopened.record(run.run_id, "solo", receipt)
    assert store.get(run.run_id).settled == largest
    assert store.record(run.run_id, "solo", receipt) == settled
