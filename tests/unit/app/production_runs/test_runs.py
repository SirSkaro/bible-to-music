from unittest.mock import Mock

import pytest

from bible_music.app.production_runs.commands import (
    ConfirmAcceptanceCommand,
    ConfirmRejectionCommand,
    ReportTimeoutCommand,
    ReserveArtistCommand,
    ReserveGenerationCommand,
    ReserveListeningCommand,
    ReserveRegionRepairCommand,
    SettleOperationCommand,
    StartProductionRunCommand,
)
from bible_music.app.production_runs.queries import GetProductionRunQuery
from bible_music.app.production_runs.runs import (
    ConfirmAcceptance,
    ConfirmRejection,
    GetProductionRun,
    ReportTimeout,
    ReserveArtist,
    ReserveGeneration,
    ReserveListening,
    ReserveRegionRepair,
    SettleOperation,
    StartProductionRun,
)
from bible_music.domain.production_run import (
    ArtistRequest,
    Evidence,
    Generation,
    Listening,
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

pytestmark = [pytest.mark.unit, pytest.mark.q2]

SONG = SongPassage(PassagePlanRevision("plan", "1"), ScriptureRange("edition", 2, 8))
LIMITS = RunLimits(USD(1_000), 6, 1)
SPACE = WorkspaceRecordingStorage(RecordingLimit(None), 0, ())


def test_start_and_reopen_the_producers_run() -> None:
    store = Mock()
    started = StartProductionRun(store)(StartProductionRunCommand(USD(1000), 6, 1))
    (run,) = store.add.call_args.args
    assert run.limits == LIMITS
    assert run.run_id == started.run_id
    assert (
        started.available_billionths,
        started.attempts_per_song,
        started.repairs_per_take,
    ) == (1000, 6, 1)
    store.get.return_value = run
    assert GetProductionRun(store)(GetProductionRunQuery(started.run_id)) == started
    store.get.assert_called_once_with(started.run_id)


def test_request_the_entire_generation_reservation_as_one_change() -> None:
    run = ProductionRun.create(LIMITS)
    request = Reservation("job", RequestPrice(USD(350)), Generation(SONG, 2))
    store = Mock()
    store.reserve.return_value = run.reserve(request, SPACE)
    view = ReserveGeneration(store)(
        ReserveGenerationCommand(run.run_id, "job", USD(350), SONG, 2)
    )
    store.reserve.assert_called_once_with(run.run_id, request)
    assert view.reserved_billionths == 350
    assert view.attempts[0].held == 2


def test_acceptance_and_settlement_are_bound_to_the_original_operation() -> None:
    run = ProductionRun.create(LIMITS).reserve(
        Reservation("duet", RequestPrice(USD(400)), Generation(SONG, 2)), SPACE
    )
    store = Mock()
    accepted = Evidence(Status.ACCEPTED, "job-1")
    store.record.return_value = run.record("duet", accepted)
    view = ConfirmAcceptance(store)(
        ConfirmAcceptanceCommand(run.run_id, "duet", "job-1")
    )
    store.record.assert_called_once_with(run.run_id, "duet", accepted)
    assert view.operations[0].job_id == "job-1"
    assert view.attempts[0].used == 2
    charge = Evidence(Status.SETTLED, charge=USD(200))
    store.record.return_value = run.record("duet", charge)
    result = SettleOperation(store)(
        SettleOperationCommand(run.run_id, "duet", USD(200))
    )
    store.record.assert_called_with(run.run_id, "duet", charge)
    assert result.spent_billionths == 200
    assert result.operations[0].charge_billionths == 200


def test_pending_and_rejected_submissions_are_distinct_evidence() -> None:
    run = ProductionRun.create(LIMITS).reserve(
        Reservation("pair", RequestPrice(USD(400)), Generation(SONG, 2)), SPACE
    )
    store = Mock()
    pending = Evidence(Status.UNCERTAIN)
    store.record.return_value = run.record("pair", pending)
    view = ReportTimeout(store)(ReportTimeoutCommand(run.run_id, "pair"))
    store.record.assert_called_once_with(run.run_id, "pair", pending)
    assert view.operations[0].status == "UNCERTAIN"
    assert view.reserved_billionths == 400
    rejected = Evidence(Status.REJECTED)
    store.record.return_value = run.record("pair", rejected)
    result = ConfirmRejection(store)(ConfirmRejectionCommand(run.run_id, "pair"))
    store.record.assert_called_with(run.run_id, "pair", rejected)
    assert result.operations[0].status == "REJECTED"
    assert result.available_billionths == 1000


def test_a_missing_maximum_never_reaches_the_ledger() -> None:
    store = Mock()
    with pytest.raises(ValueError, match="maximum"):
        ReserveGeneration(store)(
            ReserveGenerationCommand("run", "unknown", None, SONG, 1)
        )
    store.reserve.assert_not_called()


def test_non_generation_requests_use_the_correct_audio_and_only_repairs_hold_a_repair_slot() -> (
    None
):
    run = ProductionRun.create(LIMITS)
    audio = AudioRevisionRef("take", "repair-3")
    store = Mock()
    proposal = Reservation("plan", RequestPrice(USD(50)), ArtistRequest())
    run = run.reserve(proposal, SPACE)
    store.reserve.return_value = run
    view = ReserveArtist(store)(ReserveArtistCommand(run.run_id, "plan", USD(50)))
    store.reserve.assert_called_once_with(run.run_id, proposal)
    assert view.reserved_billionths == 50
    listening = Reservation("listen", RequestPrice(USD(30)), Listening(audio))
    run = run.reserve(listening, SPACE)
    store.reserve.return_value = run
    view = ReserveListening(store)(
        ReserveListeningCommand(run.run_id, "listen", USD(30), audio)
    )
    store.reserve.assert_called_with(run.run_id, listening)
    assert view.reserved_billionths == 80
    repair = Reservation("repair", RequestPrice(USD(70)), RegionRepair(audio))
    store.reserve.return_value = run.reserve(repair, SPACE)
    view = ReserveRegionRepair(store)(
        ReserveRegionRepairCommand(run.run_id, "repair", USD(70), audio)
    )
    store.reserve.assert_called_with(run.run_id, repair)
    assert view.attempts == ()
    assert view.repairs[0].held == 1
    assert view.available_billionths == 850
