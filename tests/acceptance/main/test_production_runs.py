from concurrent.futures import ThreadPoolExecutor
from functools import partial
from pathlib import Path
from threading import Barrier
from typing import Protocol

import pytest

from bible_music.app.generation.commands import (
    GenerateTakesCommand,
    ResumeGenerationCommand,
)
from bible_music.app.generation.queries import (
    GenerationHistoryQuery,
    GenerationOfferQuery,
)
from bible_music.app.passage_planning.commands import DeletePassagePlanCommand
from bible_music.app.passage_planning.delete_passage_plan import (
    DeletePassagePlan,
    PreviewPassagePlanDeletion,
)
from bible_music.app.passage_planning.errors import OutstandingGeneration
from bible_music.app.passage_planning.queries import PreviewPassagePlanDeletionQuery
from bible_music.app.production_runs.commands import (
    ConfirmAcceptanceCommand,
    ConfirmRejectionCommand,
    ReportTimeoutCommand,
    ReserveArtistCommand,
    ReserveListeningCommand,
    ReserveRegionRepairCommand,
    SettleOperationCommand,
    StartProductionRunCommand,
)
from bible_music.app.production_runs.queries import GetProductionRunQuery
from bible_music.domain.recording_storage import RecordingLimit
from bible_music.domain.take import AudioRevisionRef
from bible_music.domain.usd import USD
from bible_music.main.production import production_runs
from bible_music.storage_adapter.production_deletion import SqliteProductionDeletion
from bible_music.storage_adapter.recording_storage import SqliteRecordingStorage
from bible_music.storage_adapter.sqlite import connect

from .quoted_pair import APPROVAL, SONG, PairSession, approve_song

pytestmark = [pytest.mark.acceptance, pytest.mark.functional, pytest.mark.q2]


class ProductionScenario(Protocol):
    def request_pair(self, operation: str) -> None: ...

    def expect_history(self, *operations: str) -> None: ...

    def finish_delivery(self, operation: str) -> None: ...

    def delete_plan(self) -> None: ...

    def request_proposal(self, operation: str, maximum: int) -> None: ...

    def allow_recording_room(self, bytes_remaining: int) -> None: ...

    def request_listen(self, operation: str, maximum: int) -> None: ...

    def request_repair(self, operation: str, maximum: int) -> None: ...

    def race_for_pair(self, reason: str) -> None: ...

    def accepted(self, operation: str, job: str) -> None: ...

    def charged(self, operation: str, cents: int) -> None: ...

    def timeout(self, operation: str) -> None: ...

    def rejected_without_charge(self, operation: str) -> None: ...

    def expect_operation(
        self, operation: str, status: str, job: str | None = None
    ) -> None: ...

    def restart(self) -> None: ...

    def expect_budget(self, *, spent: int, reserved: int, available: int) -> None: ...

    def expect_attempts(self, *, used: int, held: int, remaining: int) -> None: ...


class OfflineProduction:
    def __init__(self, database: Path) -> None:
        self.database = database
        self.runs = production_runs(database)
        self.session = PairSession(database)
        self.run = self.runs.start(
            StartProductionRunCommand(
                budget=USD(10_000_000_000), attempts_per_song=6, repairs_per_take=1
            )
        )

    def _inspect_pair(self, operation: str) -> GenerateTakesCommand:
        offer = self.session.inspect(
            GenerationOfferQuery(SONG, APPROVAL, run_id=self.run.run_id)
        )
        assert offer.confirmation and offer.performances == 2
        return GenerateTakesCommand(
            APPROVAL,
            SONG,
            self.run.attempts_per_song,
            operation,
            USD(self.run.budget_billionths),
            offer.confirmation,
            run_id=self.run.run_id,
        )

    def request_pair(self, operation: str) -> None:
        self.session.generate(self._inspect_pair(operation))
        self.run = self.runs.get(GetProductionRunQuery(self.run.run_id))

    def expect_history(self, *operations: str) -> None:
        history = self.session.history(GenerationHistoryQuery(SONG))
        assert tuple(
            (item.progress.run_id, item.progress.operation_id)
            for item in history.entries
        ) == tuple((self.run.run_id, operation) for operation in operations)

    def finish_delivery(self, operation: str) -> None:
        finished = self.session.resume(
            ResumeGenerationCommand(self.run.run_id, operation)
        )
        assert not finished.outstanding

    def delete_plan(self) -> None:
        storage = SqliteProductionDeletion(partial(connect, self.database))
        plan = SONG.plan_revision
        preview = PreviewPassagePlanDeletion(storage)(
            PreviewPassagePlanDeletionQuery(plan)
        )
        DeletePassagePlan(storage)(DeletePassagePlanCommand(plan, preview.confirmation))

    def request_proposal(self, operation: str, maximum: int) -> None:
        self.run = self.runs.reserve_artist(
            ReserveArtistCommand(self.run.run_id, operation, USD(maximum * 10_000_000))
        )

    def allow_recording_room(self, bytes_remaining: int) -> None:
        storage = SqliteRecordingStorage(partial(connect, self.database))
        used = storage.read_recording_storage().used_bytes
        storage.set_recording_limit(RecordingLimit(used + bytes_remaining))

    def request_listen(self, operation: str, maximum: int) -> None:
        audio = AudioRevisionRef("repeated-chorus", "original")
        self.run = self.runs.reserve_listening(
            ReserveListeningCommand(
                self.run.run_id, operation, USD(maximum * 10_000_000), audio
            )
        )

    def request_repair(self, operation: str, maximum: int) -> None:
        parent = AudioRevisionRef("repeated-chorus", "original")
        self.run = self.runs.reserve_region_repair(
            ReserveRegionRepairCommand(
                self.run.run_id, operation, USD(maximum * 10_000_000), parent
            )
        )

    def race_for_pair(self, reason: str) -> None:
        start = Barrier(2)

        def request(operation: str) -> str | None:
            command = self._inspect_pair(operation)
            start.wait(timeout=5)
            try:
                self.session.generate(command)
            except ValueError as refusal:
                return str(refusal)
            return None

        with ThreadPoolExecutor(max_workers=2) as workers:
            outcomes = list(workers.map(request, ("first pair", "second pair")))
        assert outcomes.count(None) == 1
        assert any(reason in refusal for refusal in outcomes if refusal)
        self.restart()

    def accepted(self, operation: str, job: str) -> None:
        self.run = self.runs.accept(
            ConfirmAcceptanceCommand(self.run.run_id, operation, job)
        )

    def charged(self, operation: str, cents: int) -> None:
        self.run = self.runs.settle(
            SettleOperationCommand(self.run.run_id, operation, USD(cents * 10_000_000))
        )

    def timeout(self, operation: str) -> None:
        self.run = self.runs.timeout(ReportTimeoutCommand(self.run.run_id, operation))

    def rejected_without_charge(self, operation: str) -> None:
        self.run = self.runs.reject(ConfirmRejectionCommand(self.run.run_id, operation))

    def expect_operation(
        self, operation: str, status: str, job: str | None = None
    ) -> None:
        (entry,) = self.run.operations
        assert (entry.operation_id, entry.status, entry.job_id) == (
            operation,
            status,
            job,
        )

    def restart(self) -> None:
        self.runs = production_runs(self.database)
        self.session = PairSession(self.database)
        self.run = self.runs.get(GetProductionRunQuery(self.run.run_id))

    def expect_budget(self, *, spent: int, reserved: int, available: int) -> None:
        assert self.run.budget_billionths == 10_000_000_000
        assert self.run.spent_billionths == 10_000_000 * spent
        assert self.run.reserved_billionths == 10_000_000 * reserved
        assert self.run.available_billionths == 10_000_000 * available

    def expect_attempts(self, *, used: int, held: int, remaining: int) -> None:
        (attempts,) = self.run.attempts
        assert attempts.used == used
        assert attempts.held == held
        assert attempts.remaining == remaining


@pytest.fixture
def production(review_database: Path, chorus_arrangements: None) -> ProductionScenario:
    approve_song(review_database)
    return OfflineProduction(review_database)


def test_every_generation_can_be_finished_after_restart_and_deletion_keeps_the_ledger(
    production: ProductionScenario,
) -> None:
    production.request_pair("first")
    production.accepted("first", job="job-1")
    production.finish_delivery("first")
    production.request_pair("second")
    production.charged("second", 130)
    production.restart()
    production.expect_budget(spent=430, reserved=0, available=570)
    production.expect_history("first", "second")
    with pytest.raises(OutstandingGeneration):
        production.delete_plan()
    production.finish_delivery("second")
    production.delete_plan()
    production.restart()
    production.expect_budget(spent=430, reserved=0, available=570)
    production.expect_attempts(used=4, held=0, remaining=2)


def test_resolve_a_timeout_under_the_same_identity_and_recover_the_known_job(
    production: ProductionScenario,
) -> None:
    production.request_pair("pair")
    production.timeout("pair")
    production.restart()
    production.expect_operation("pair", "UNCERTAIN")
    production.expect_attempts(used=0, held=2, remaining=4)
    production.expect_budget(spent=0, reserved=300, available=700)
    with pytest.raises(ValueError, match="already"):
        production.request_pair("pair")
    production.accepted("pair", "job-27")
    production.restart()
    production.expect_operation("pair", "ACCEPTED", "job-27")
    production.charged("pair", 130)
    production.charged("pair", 130)
    production.expect_budget(spent=130, reserved=0, available=870)
    production.expect_attempts(used=2, held=0, remaining=4)


def test_the_job_can_be_identified_after_the_debit_without_spending_again(
    production: ProductionScenario,
) -> None:
    production.request_pair("pair")
    production.charged("pair", 130)
    production.restart()
    production.accepted("pair", "job-27")
    production.restart()
    production.expect_operation("pair", "SETTLED", "job-27")
    production.expect_budget(spent=130, reserved=0, available=870)
    production.expect_attempts(used=2, held=0, remaining=4)
    production.finish_delivery("pair")
    production.delete_plan()


def test_only_confirmed_zero_work_rejection_returns_both_reservations(
    production: ProductionScenario,
) -> None:
    production.request_pair("all")
    production.timeout("all")
    production.rejected_without_charge("all")
    production.restart()
    production.expect_operation("all", "REJECTED")
    production.expect_budget(spent=0, reserved=0, available=1000)
    production.expect_attempts(used=0, held=0, remaining=6)
    production.request_pair("replacement")


def test_only_one_worker_can_reserve_the_last_three_dollars(
    production: ProductionScenario,
) -> None:
    production.request_proposal("planning", 600)
    production.charged("planning", 600)
    production.request_proposal("arranging", 100)
    production.race_for_pair(reason="budget")
    production.expect_budget(spent=600, reserved=400, available=0)
    production.expect_attempts(used=0, held=2, remaining=4)


def test_only_one_worker_can_claim_the_last_two_attempts(
    production: ProductionScenario,
) -> None:
    production.request_pair("first")
    production.charged("first", 50)
    production.request_pair("second")
    production.charged("second", 50)
    production.race_for_pair(reason="attempts")
    production.expect_budget(spent=100, reserved=300, available=600)
    production.expect_attempts(used=4, held=2, remaining=0)


def test_only_new_takes_stop_when_the_recording_limit_is_reached(
    registered_choruses: None,
    production: ProductionScenario,
) -> None:
    production.allow_recording_room(bytes_remaining=1)
    production.request_pair("pair")
    production.allow_recording_room(bytes_remaining=0)
    production.charged("pair", 200)
    with pytest.raises(ValueError, match="recording limit"):
        production.request_pair("extra")
    production.request_listen("check", 20)
    production.request_repair("repair", 150)
    production.restart()
    with pytest.raises(ValueError, match="repair"):
        production.request_repair("another edit", 150)
    production.expect_budget(spent=200, reserved=170, available=630)
    production.expect_attempts(used=2, held=0, remaining=4)
