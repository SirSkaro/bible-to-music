"""Wire offline production accounting without loading Qt or provider clients."""

from functools import partial
from pathlib import Path
from typing import NamedTuple

from bible_music.app.production_runs import runs
from bible_music.app.production_runs.ports import inbound
from bible_music.storage_adapter.production_runs import SqliteProductionRuns
from bible_music.storage_adapter.sqlite import connect, initialize_schema


class ProductionRuns(NamedTuple):
    start: inbound.StartProductionRunPort
    get: inbound.GetProductionRunPort
    reserve_artist: inbound.ReserveArtistPort
    reserve_generation: inbound.ReserveGenerationPort
    reserve_listening: inbound.ReserveListeningPort
    reserve_region_repair: inbound.ReserveRegionRepairPort
    timeout: inbound.ReportTimeoutPort
    accept: inbound.ConfirmAcceptancePort
    settle: inbound.SettleOperationPort
    reject: inbound.ConfirmRejectionPort


def production_runs(database: Path) -> ProductionRuns:
    connection = partial(connect, database)
    with connection() as opened:
        initialize_schema(opened)
    store = SqliteProductionRuns(connection)
    return ProductionRuns(
        start=runs.StartProductionRun(store),
        get=runs.GetProductionRun(store),
        reserve_artist=runs.ReserveArtist(store),
        reserve_generation=runs.ReserveGeneration(store),
        reserve_listening=runs.ReserveListening(store),
        reserve_region_repair=runs.ReserveRegionRepair(store),
        timeout=runs.ReportTimeout(store),
        accept=runs.ConfirmAcceptance(store),
        settle=runs.SettleOperation(store),
        reject=runs.ConfirmRejection(store),
    )
