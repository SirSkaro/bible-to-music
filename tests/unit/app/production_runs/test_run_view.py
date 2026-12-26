from dataclasses import FrozenInstanceError, fields, replace

import pytest

from bible_music.app.production_runs import commands
from bible_music.app.production_runs.mapping.run import to_run_view
from bible_music.app.production_runs.queries import GetProductionRunQuery
from bible_music.app.production_runs.views import (
    PaidOperationView,
    SongAttemptsView,
    TakeRepairsView,
)
from bible_music.app.views import SongPassageView, TakeAudioReferenceView
from bible_music.domain.production_run import (
    ArtistRequest,
    Evidence,
    Generation,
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

pytestmark = [pytest.mark.unit, pytest.mark.q1]

SONG = SongPassage(PassagePlanRevision("plan", "2"), ScriptureRange("edition", 3, 8))
AUDIO = AudioRevisionRef("take", "child")


def test_the_run_exposes_every_reservation_and_exact_recovery_target() -> None:
    space = WorkspaceRecordingStorage(RecordingLimit(1000), 300, ())
    run = ProductionRun.create(RunLimits(USD(1_000), 6, 2))
    for request in (
        Reservation("plan", RequestPrice(USD(100)), ArtistRequest()),
        Reservation(
            "pair", RequestPrice(USD(400), PriceBasis.ESTIMATE), Generation(SONG, 2)
        ),
        Reservation("listen", RequestPrice(USD(25)), Listening(AUDIO)),
        Reservation("edit", RequestPrice(USD(75)), RegionRepair(AUDIO)),
    ):
        run = run.reserve(request, space)
    run = run.record("plan", Evidence(Status.SETTLED, charge=USD(40)))
    run = run.record("pair", Evidence(Status.ACCEPTED, "job-9"))
    run = run.record("edit", Evidence(Status.UNCERTAIN))

    view = to_run_view(run)
    song = SongPassageView("plan", "2", "edition", 3, 8)
    audio = TakeAudioReferenceView("take", "child")
    assert (
        view.spent_billionths,
        view.reserved_billionths,
        view.available_billionths,
    ) == (
        440,
        100,
        460,
    )
    assert (view.calculated_billionths, view.settled_billionths) == (400, 40)
    assert view.overrun_billionths == 0
    assert view.attempts == (SongAttemptsView(song, 2, 0, 4),)
    assert view.repairs == (TakeRepairsView("take", 0, 1, 1),)
    assert view.operations == (
        PaidOperationView(
            "plan", 100, "SETTLED", None, 40, "artist", None, 0, None, "maximum"
        ),
        PaidOperationView(
            "pair",
            400,
            "ACCEPTED",
            "job-9",
            None,
            "generation",
            song,
            2,
            None,
            "estimate",
        ),
        PaidOperationView(
            "listen", 25, "RESERVED", None, None, "listening", None, 0, audio, "maximum"
        ),
        PaidOperationView(
            "edit",
            75,
            "UNCERTAIN",
            None,
            None,
            "region_repair",
            None,
            0,
            audio,
            "maximum",
        ),
    )
    for value in (view, *view.attempts, *view.repairs, *view.operations):
        field = fields(value)[0].name
        with pytest.raises(FrozenInstanceError):
            setattr(value, field, None)
        with pytest.raises(TypeError, match="requires a value"):
            replace(value, **{field: None})


@pytest.mark.parametrize(
    "request_value",
    [
        commands.StartProductionRunCommand(USD(1000), 6, 1),
        commands.ReserveArtistCommand("run", "operation", USD(200)),
        commands.ReserveListeningCommand("run", "operation", USD(200), AUDIO),
        commands.ReserveRegionRepairCommand("run", "operation", USD(200), AUDIO),
        commands.ConfirmAcceptanceCommand("run", "operation", "job"),
        commands.ReportTimeoutCommand("run", "operation"),
        commands.ConfirmRejectionCommand("run", "operation"),
        commands.SettleOperationCommand("run", "operation", USD(175)),
        GetProductionRunQuery("run"),
    ],
)
def test_ledger_requests_are_immutable(request_value: object) -> None:
    with pytest.raises(FrozenInstanceError):
        setattr(request_value, fields(request_value)[0].name, None)


def test_the_run_distinguishes_a_disputed_receipt_from_spending() -> None:
    reservation = Reservation("pair", RequestPrice(USD(300)), Generation(SONG, 2))
    operation = PaidOperation(
        reservation, Evidence(Status.ACCEPTED, "job"), disputed_charge=USD(301)
    )
    run = ProductionRun.reconstitute("run", RunLimits(USD(300), 2, 0), (operation,))
    view = to_run_view(run)
    assert view.operations[0].disputed_charge_billionths == 301
    assert view.operations[0].charge_billionths is None
    assert view.spent_billionths == 300
