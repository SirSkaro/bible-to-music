from typing import Protocol

from bible_music.domain.production_run import Evidence, ProductionRun, Reservation


class RunWriter(Protocol):
    def add(self, run: ProductionRun) -> None: ...


class RunReader(Protocol):
    def get(self, run_id: str) -> ProductionRun: ...


class Reservations(Protocol):
    def reserve(self, run_id: str, reservation: Reservation) -> ProductionRun:
        """Apply the run decision against current workspace usage in one transaction."""
        ...


class EvidenceRecorder(Protocol):
    def record(
        self, run_id: str, operation_id: str, evidence: Evidence
    ) -> ProductionRun:
        """Reconcile the original operation under the same write lock as admission."""
        ...
