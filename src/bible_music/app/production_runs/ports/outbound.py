from typing import Protocol

from bible_music.domain.production_run import Evidence, ProductionRun, RequestPrice
from bible_music.domain.take import AudioRevisionRef


class RunWriter(Protocol):
    def add(self, run: ProductionRun) -> None: ...


class RunReader(Protocol):
    def get(self, run_id: str) -> ProductionRun: ...


class ArtistReservations(Protocol):
    def reserve_artist(
        self, run_id: str, operation_id: str, price: RequestPrice
    ) -> ProductionRun: ...


class ListeningReservations(Protocol):
    def reserve_listening(
        self,
        run_id: str,
        operation_id: str,
        price: RequestPrice,
        audio: AudioRevisionRef,
    ) -> ProductionRun: ...


class RegionRepairReservations(Protocol):
    def reserve_region_repair(
        self,
        run_id: str,
        operation_id: str,
        price: RequestPrice,
        parent: AudioRevisionRef,
    ) -> ProductionRun: ...


class EvidenceRecorder(Protocol):
    def record(
        self, run_id: str, operation_id: str, evidence: Evidence
    ) -> ProductionRun:
        """Reconcile the original operation under the same write lock as admission."""
        ...
