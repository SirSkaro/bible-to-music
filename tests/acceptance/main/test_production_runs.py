from concurrent.futures import ThreadPoolExecutor
from functools import partial
from pathlib import Path
from threading import Barrier
from typing import Protocol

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
from bible_music.domain.recording_storage import RecordingLimit
from bible_music.domain.scripture import (
    PassagePlanRevision,
    ScriptureRange,
    SongPassage,
)
from bible_music.domain.take import AudioRevisionRef
from bible_music.domain.usd import USD
from bible_music.main.production import production_runs
from bible_music.storage_adapter.recording_storage import SqliteRecordingStorage
from bible_music.storage_adapter.sqlite import connect

pytestmark = [pytest.mark.acceptance, pytest.mark.functional, pytest.mark.q2]


class ProductionScenario(Protocol):
    def request_performances(
        self, operation: str, choices: int, maximum: int
    ) -> None: ...

    def request_proposal(self, operation: str, maximum: int) -> None: ...

    def allow_recording_room(self, bytes_remaining: int) -> None: ...

    def request_listen(self, operation: str, maximum: int) -> None: ...

    def request_repair(self, operation: str, maximum: int) -> None: ...

    def race_for_pair(self, maximum: int, reason: str) -> None: ...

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
    song = SongPassage(
        PassagePlanRevision("synthetic-plan", "1"),
        ScriptureRange("synthetic-edition-1", 10, 16),
    )

    def __init__(self, database: Path) -> None:
        self.database = database
        self.runs = production_runs(database)
        self.run = self.runs.start(
            StartProductionRunCommand(
                budget=USD(10_000_000_000), attempts_per_song=6, repairs_per_take=1
            )
        )

    def request_performances(self, operation: str, choices: int, maximum: int) -> None:
        self.run = self.runs.reserve_generation(
            ReserveGenerationCommand(
                self.run.run_id,
                operation,
                USD(maximum * 10_000_000),
                self.song,
                choices,
            )
        )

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

    def race_for_pair(self, maximum: int, reason: str) -> None:
        start = Barrier(2)

        def request(operation: str) -> str | None:
            command = ReserveGenerationCommand(
                self.run.run_id, operation, USD(maximum * 10_000_000), self.song, 2
            )
            start.wait(timeout=5)
            try:
                self.runs.reserve_generation(command)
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
def production(review_database: Path) -> ProductionScenario:
    return OfflineProduction(review_database)


def test_two_performances_hold_two_attempts_and_the_full_quote_across_restart(
    production: ProductionScenario,
) -> None:
    production.request_performances("duet", choices=2, maximum=300)
    production.restart()
    production.expect_budget(spent=0, reserved=300, available=700)
    production.expect_attempts(used=0, held=2, remaining=4)


def test_five_accepted_performances_leave_no_room_for_another_pair_even_if_the_job_failed(
    production: ProductionScenario,
) -> None:
    production.request_performances("first", choices=5, maximum=700)
    production.accepted("first", job="job-41")
    production.expect_budget(spent=700, reserved=0, available=300)
    production.expect_attempts(used=5, held=0, remaining=1)
    production.charged("first", cents=450)
    with pytest.raises(ValueError, match="attempts"):
        production.request_performances("next", choices=2, maximum=300)
    production.restart()
    production.expect_budget(spent=450, reserved=0, available=550)
    production.expect_attempts(used=5, held=0, remaining=1)


def test_resolve_a_timeout_under_the_same_identity_and_recover_the_known_job(
    production: ProductionScenario,
) -> None:
    production.request_performances("pair", choices=2, maximum=300)
    production.timeout("pair")
    production.restart()
    production.expect_operation("pair", "UNCERTAIN")
    production.expect_attempts(used=0, held=2, remaining=4)
    production.expect_budget(spent=0, reserved=300, available=700)
    with pytest.raises(ValueError, match="already"):
        production.request_performances("pair", choices=2, maximum=300)
    production.accepted("pair", "job-27")
    production.restart()
    production.expect_operation("pair", "ACCEPTED", "job-27")
    production.charged("pair", 130)
    production.charged("pair", 130)
    production.expect_budget(spent=130, reserved=0, available=870)
    production.expect_attempts(used=2, held=0, remaining=4)


def test_only_confirmed_zero_work_rejection_returns_both_reservations(
    production: ProductionScenario,
) -> None:
    production.request_performances("all", choices=6, maximum=1000)
    production.timeout("all")
    production.rejected_without_charge("all")
    production.restart()
    production.expect_operation("all", "REJECTED")
    production.expect_budget(spent=0, reserved=0, available=1000)
    production.expect_attempts(used=0, held=0, remaining=6)
    production.request_performances("replacement", choices=6, maximum=1000)


def test_only_one_worker_can_reserve_the_last_three_dollars(
    production: ProductionScenario,
) -> None:
    production.request_proposal("planning", 600)
    production.charged("planning", 600)
    production.request_proposal("arranging", 100)
    production.race_for_pair(maximum=300, reason="budget")
    production.expect_budget(spent=600, reserved=400, available=0)
    production.expect_attempts(used=0, held=2, remaining=4)


def test_only_one_worker_can_claim_the_last_two_attempts(
    production: ProductionScenario,
) -> None:
    production.request_performances("four", choices=4, maximum=200)
    production.charged("four", 100)
    production.race_for_pair(maximum=300, reason="attempts")
    production.expect_budget(spent=100, reserved=300, available=600)
    production.expect_attempts(used=4, held=2, remaining=0)


def test_only_new_takes_stop_when_the_recording_limit_is_reached(
    registered_choruses: None,
    production: ProductionScenario,
) -> None:
    production.allow_recording_room(bytes_remaining=1)
    production.request_performances("pair", choices=2, maximum=300)
    production.allow_recording_room(bytes_remaining=0)
    production.charged("pair", 200)
    with pytest.raises(ValueError, match="recording limit"):
        production.request_performances("extra", choices=1, maximum=100)
    production.request_listen("check", 20)
    production.request_repair("repair", 150)
    production.restart()
    with pytest.raises(ValueError, match="repair"):
        production.request_repair("another edit", 150)
    production.expect_budget(spent=200, reserved=170, available=630)
    production.expect_attempts(used=2, held=0, remaining=4)
