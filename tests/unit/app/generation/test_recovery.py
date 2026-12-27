from collections.abc import Callable
from dataclasses import FrozenInstanceError, replace
from hashlib import sha256
from unittest.mock import Mock

import pytest

from bible_music.app.generation.commands import ResumeGenerationCommand
from bible_music.app.generation.errors import RecordingUnavailable, RecoveryFailed
from bible_music.app.generation.generation import GetGenerationHistory, ResumeGeneration
from bible_music.app.generation.mapping.generation import (
    generation_history,
    generation_progress,
)
from bible_music.app.generation.queries import GenerationHistoryQuery
from bible_music.domain.arrangement import ArrangementRevision
from bible_music.domain.generation_progress import (
    GenerationProgress,
    GenerationReport,
    Recording,
)
from bible_music.domain.generation_request import (
    GeneratedPerformance,
    GenerationRequest,
    GeneratorIdentity,
)
from bible_music.domain.production_run import (
    Evidence,
    Generation,
    PaidOperation,
    RequestPrice,
    Reservation,
    Status,
)
from bible_music.domain.scripture import (
    PassagePlanRevision,
    ScriptureRange,
    SongPassage,
)
from bible_music.domain.usd import USD

pytestmark = [pytest.mark.unit, pytest.mark.q2]
SONG = SongPassage(PassagePlanRevision("plan", "1"), ScriptureRange("test", 0, 2))
REQUEST = GenerationRequest(
    ArrangementRevision("music", "3"),
    GeneratorIdentity("local", "Studio"),
    "Sing together.",
    None,
    "Solo",
)


def route(generator: Mock) -> dict[GeneratorIdentity, Callable[[], Mock]]:
    generator.identity.return_value = replace(REQUEST.generator)
    return {REQUEST.generator: lambda: generator}


COMMAND = ResumeGenerationCommand("run", "pair")
HELD = GenerationProgress(
    "run",
    REQUEST,
    PaidOperation(Reservation("pair", RequestPrice(USD(3_000)), Generation(SONG, 2))),
)
SETTLED = Evidence(Status.SETTLED, "job", USD(1_750))
SAVED = (Recording("first", "one"), Recording("second", "two"))


def test_history_distinguishes_outstanding_work_from_a_route_to_resume_it() -> None:
    reader, open_session = Mock(), Mock()
    unavailable = replace(
        HELD,
        request=replace(REQUEST, generator=GeneratorIdentity("other", "Studio")),
        operation=PaidOperation(
            replace(HELD.operation.reservation, operation_id="old")
        ),
    )
    done = replace(
        HELD,
        operation=PaidOperation(
            replace(HELD.operation.reservation, operation_id="done")
        ),
    ).advance(GenerationReport(Evidence(Status.ACCEPTED), ()))
    reader.generations.return_value = unavailable, done, HELD
    history = GetGenerationHistory(reader, {REQUEST.generator: open_session})

    entries = history(GenerationHistoryQuery(SONG)).entries

    reader.generations.assert_called_once_with(SONG)
    assert [
        (entry.progress.operation_id, entry.progress.outstanding, entry.can_resume)
        for entry in entries
    ] == [("old", True, False), ("done", False, False), ("pair", True, True)]
    open_session.assert_not_called()


def test_recover_only_the_missing_recording_even_when_the_operation_is_settled() -> (
    None
):
    ledger, generator, takes = Mock(), Mock(), Mock()
    partial = replace(
        HELD,
        operation=HELD.operation.record(SETTLED),
        recordings=(SAVED[0], Recording("second")),
    )
    ledger.progress.side_effect = [partial, replace(partial, recordings=SAVED)]
    generator.retrieve.return_value = b"second audio"
    result = ResumeGeneration(ledger, route(generator), takes)(COMMAND)
    generator.submit.assert_not_called()
    generator.reconcile.assert_not_called()
    generator.retrieve.assert_called_once_with(partial, "second")
    ledger.record_progress.assert_not_called()
    run, operation, take, audio = takes.register_generated_take.call_args.args
    assert (run, operation) == ("run", "pair")
    assert take.arrangement_revision == REQUEST.approval
    assert take.original_audio.sha256 == sha256(b"second audio").hexdigest()
    assert audio == GeneratedPerformance("second", b"second audio")
    assert result.take_ids == ("one", "two")
    assert result.charge_billionths == 1750
    assert not result.outstanding


@pytest.mark.parametrize(
    "original", [HELD, HELD.advance(GenerationReport(Evidence(Status.UNCERTAIN)))]
)
def test_reconcile_a_missing_submission_reply_under_its_original_identity(
    original: GenerationProgress,
) -> None:
    records, recovery, takes = Mock(), Mock(), Mock()
    records.progress.return_value = original
    report = GenerationReport(Evidence(Status.ACCEPTED, "job"))
    recovery.reconcile.return_value = report
    records.record_progress.return_value = original.advance(report)
    result = ResumeGeneration(records, route(recovery), takes)(COMMAND)
    records.progress.assert_called_once_with("run", "pair")
    recovery.reconcile.assert_called_once_with(original)
    records.record_progress.assert_called_once_with("run", "pair", report)
    records.admit.assert_not_called()
    recovery.submit.assert_not_called()
    recovery.retrieve.assert_not_called()
    assert result.status == "ACCEPTED"
    assert result.awaiting_results and result.outstanding
    assert result.charge_billionths is None and result.held_billionths == 0
    assert result.calculated_billionths == 3000
    assert (result.price_billionths, result.price_basis) == (3000, "maximum")


def test_finished_work_never_requires_a_billing_lookup() -> None:
    records, recovery, takes = Mock(), Mock(), Mock()
    known = replace(
        HELD,
        operation=HELD.operation.record(Evidence(Status.ACCEPTED, "job")),
        recordings=SAVED,
    )
    records.progress.return_value = known
    resume = ResumeGeneration(records, route(recovery), takes)
    result = resume(COMMAND)
    assert result.calculated_billionths == 3000 and result.charge_billionths is None
    assert not result.outstanding
    assert resume(COMMAND) == result
    assert ResumeGeneration(records, {}, takes)(COMMAND) == result
    recovery.reconcile.assert_not_called()
    records.record_progress.assert_not_called()
    recovery.retrieve.assert_not_called()
    recovery.submit.assert_not_called()
    takes.register_generated_take.assert_not_called()


def test_a_missing_receipt_does_not_delay_retrieval_after_a_temporary_failure() -> None:
    records, recovery, takes = Mock(), Mock(), Mock()
    job = HELD.advance(
        GenerationReport(Evidence(Status.ACCEPTED, "job"), ("first", "second"))
    )
    partial = replace(job, recordings=(Recording("first"), SAVED[1]))
    records.progress.side_effect = [job, partial]
    recovery.retrieve.side_effect = [RecoveryFailed("Try again."), b"second"]
    result = ResumeGeneration(records, route(recovery), takes)(COMMAND)
    assert result.take_ids == ("two",) and result.pending == ("first",)
    assert result.calculated_billionths == 3000 and result.charge_billionths is None
    assert result.failures == ("Try again.",)
    recovery.reconcile.assert_not_called()
    assert result.outstanding and not result.awaiting_results
    records.mark_unavailable.assert_not_called()
    records.record_progress.assert_not_called()


def test_a_permanently_unavailable_result_is_explained_after_reopen() -> None:
    records, recovery, takes = Mock(), Mock(), Mock()
    job = HELD.advance(GenerationReport(SETTLED, ("lost",)))
    finished = replace(
        job, recordings=(Recording("lost", unavailable="Download expired."),)
    )
    records.progress.side_effect = [job, finished, finished]
    recovery.retrieve.side_effect = RecordingUnavailable("Download expired.")
    resume = ResumeGeneration(records, route(recovery), takes)
    result = resume(COMMAND)
    assert result == resume(COMMAND)
    assert not result.outstanding and not result.take_ids
    assert result.failures == ("Download expired.",)
    records.mark_unavailable.assert_called_once_with(
        "run", "pair", "lost", "Download expired."
    )
    recovery.retrieve.assert_called_once_with(job, "lost")


def test_the_progress_projection_distinguishes_rejection_from_unresolved_acceptance() -> (
    None
):
    held = generation_progress(HELD)
    assert (held.run_id, held.operation_id, held.arrangement_id, held.revision) == (
        "run",
        "pair",
        "music",
        "3",
    )
    assert held.status == "RESERVED" and held.performances == 2
    assert held.awaiting_results
    declined = generation_progress(
        HELD.advance(GenerationReport(Evidence(Status.REJECTED)))
    )
    assert not declined.awaiting_results and not declined.outstanding
    assert declined.status == "REJECTED" and declined.held_billionths == 0


def test_history_preserves_the_song_and_recovery_permission_at_inspection() -> None:
    query = GenerationHistoryQuery(SONG)
    history = generation_history(((HELD, False),))
    with pytest.raises(FrozenInstanceError):
        query.song = SONG
    with pytest.raises(FrozenInstanceError):
        history.entries[0].can_resume = True
    with pytest.raises(FrozenInstanceError):
        history.entries = ()


def test_resume_names_and_projects_an_immutable_operation() -> None:
    view = generation_progress(HELD)
    with pytest.raises(FrozenInstanceError):
        COMMAND.operation_id = "other"
    with pytest.raises(FrozenInstanceError):
        view.take_ids = ("new",)


def test_a_temporary_check_failure_leaves_an_unknown_submission_outstanding() -> None:
    records, recovery, takes = Mock(), Mock(), Mock()
    records.progress.return_value = HELD
    recovery.reconcile.side_effect = RecoveryFailed("Check again later.")
    result = ResumeGeneration(records, route(recovery), takes)(COMMAND)
    assert result.failures == ("Check again later.",)
    assert result.status == "RESERVED" and result.awaiting_results
    assert result.held_billionths == 3000 and not result.take_ids
    records.record_progress.assert_not_called()
    recovery.submit.assert_not_called()
    recovery.retrieve.assert_not_called()


def test_an_identified_result_precedes_download_even_after_a_process_interruption() -> (
    None
):
    records, recovery, takes = Mock(), Mock(), Mock()
    records.progress.return_value = HELD
    report = GenerationReport(SETTLED, ("first", "second"))
    latest = HELD.advance(report)
    recovery.reconcile.return_value = report
    records.record_progress.return_value = latest

    def interrupt(progress: GenerationProgress, result_id: str) -> bytes:
        records.record_progress.assert_called_once_with("run", "pair", report)
        assert progress == latest and result_id == "first"
        raise InterruptedError("Shutdown")

    recovery.retrieve.side_effect = interrupt
    with pytest.raises(InterruptedError, match="Shutdown"):
        ResumeGeneration(records, route(recovery), takes)(COMMAND)
    records.mark_unavailable.assert_not_called()
    takes.register_generated_take.assert_not_called()


@pytest.mark.parametrize("miswired", [True, False])
def test_missing_or_mismatched_generator_keeps_the_original_hold(
    miswired: bool,
) -> None:
    records, different, takes = Mock(), Mock(), Mock()
    records.progress.return_value = HELD
    different.identity.return_value = replace(REQUEST.generator, provider="other")
    key = REQUEST.generator if miswired else different.identity()
    result = ResumeGeneration(records, {key: lambda: different}, takes)(COMMAND)
    assert result.outstanding and result.held_billionths == 3000
    assert "original generator" in result.failures[0]
    different.reconcile.assert_not_called()
    different.retrieve.assert_not_called()
    records.record_progress.assert_not_called()


def test_each_resume_opens_fresh_access_to_the_original_job() -> None:
    records, takes = Mock(), Mock()
    records.progress.return_value = HELD.advance(
        GenerationReport(Evidence(Status.ACCEPTED, "job"))
    )
    first, rotated = Mock(), Mock()
    for recovery in (first, rotated):
        recovery.identity.return_value = REQUEST.generator
    first.reconcile.side_effect = RecoveryFailed("Restore access.")
    rotated.reconcile.return_value = GenerationReport(SETTLED, ())
    records.record_progress.return_value = HELD.advance(GenerationReport(SETTLED, ()))
    resume = ResumeGeneration(
        records, {REQUEST.generator: Mock(side_effect=[first, rotated])}, takes
    )
    assert resume(COMMAND).failures == ("Restore access.",)
    assert resume(COMMAND).charge_billionths == 1750


def test_a_disputed_receipt_is_separate_from_spending_and_delivery_failures() -> None:
    settled = HELD.advance(GenerationReport(SETTLED))
    report = GenerationReport(Evidence(Status.SETTLED, "job", USD(0)), ())
    result = generation_progress(settled.advance(report))
    assert result.disputed_charge_billionths == 0
    assert result.charge_billionths == 1_750
    assert result.calculated_billionths == 0
    assert result.failures == ()
    assert not result.outstanding


def test_loss_without_a_result_explains_why_a_settled_job_no_longer_needs_resume() -> (
    None
):
    records, recovery, takes = Mock(), Mock(), Mock()
    job = HELD.advance(GenerationReport(SETTLED))
    loss = GenerationReport(None, delivery_loss="Permanently unavailable.")
    records.progress.side_effect = [job, job.advance(loss)]
    records.record_progress.return_value = job.advance(loss)
    recovery.reconcile.return_value = loss
    resume = ResumeGeneration(records, route(recovery), takes)
    result = resume(COMMAND)
    assert result == resume(COMMAND)
    assert not result.awaiting_results and not result.outstanding
    assert result.failures == ("Permanently unavailable.",)
    assert result.charge_billionths == 1750
    recovery.reconcile.assert_called_once_with(job)
    recovery.retrieve.assert_not_called()
