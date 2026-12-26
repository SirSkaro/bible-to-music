from typing import assert_never

from bible_music.app.song_passage_view import to_song_passage_view
from bible_music.app.views import TakeAudioReferenceView
from bible_music.domain.production_run import (
    ArtistRequest,
    Generation,
    Listening,
    PaidOperation,
    ProductionRun,
    RegionRepair,
)

from ..views import (
    PaidOperationView,
    ProductionRunView,
    SongAttemptsView,
    TakeRepairsView,
)


def to_run_view(run: ProductionRun) -> ProductionRunView:
    balance = run.balance
    return ProductionRunView(
        run.run_id,
        balance.cap.billionths,
        run.limits.attempts_per_song,
        run.limits.repairs_per_take,
        balance.spent.billionths,
        balance.calculated.billionths,
        balance.settled.billionths,
        balance.reserved.billionths,
        balance.available.billionths,
        balance.overrun.billionths,
        tuple(
            SongAttemptsView(
                to_song_passage_view(song), count.used, count.held, count.remaining
            )
            for song, count in run.attempts.items()
        ),
        tuple(
            TakeRepairsView(take, count.used, count.held, count.remaining)
            for take, count in run.repairs.items()
        ),
        tuple(_operation_view(op) for op in run.operations),
    )


def _operation_view(op: PaidOperation) -> PaidOperationView:
    reservation, evidence = op.reservation, op.evidence
    disputed = op.disputed_charge
    song = audio = None
    choices = 0
    match reservation.work:
        case Generation(passage, choices):
            kind = "generation"
            song = to_song_passage_view(passage)
        case ArtistRequest():
            kind = "artist"
        case Listening(revision):
            kind = "listening"
            audio = TakeAudioReferenceView(revision.take_id, revision.revision)
        case RegionRepair(parent):
            kind = "region_repair"
            audio = TakeAudioReferenceView(parent.take_id, parent.revision)
        case unexpected:
            assert_never(unexpected)
    return PaidOperationView(
        reservation.operation_id,
        reservation.price.amount.billionths,
        evidence.status.name,
        evidence.job_id,
        evidence.charge.billionths if evidence.charge is not None else None,
        kind,
        song,
        choices,
        audio,
        reservation.price.basis.value,
        disputed.billionths if disputed is not None else None,
    )
