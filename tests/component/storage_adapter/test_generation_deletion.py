"""Outstanding work protects a plan. Deletion retires the corresponding results."""

from contextlib import nullcontext
from hashlib import sha256
from pathlib import Path
from sqlite3 import Connection

import pytest

from bible_music.app.deletion_impact import plan_deletion_confirmation
from bible_music.app.generation.errors import RegistrationFailed
from bible_music.app.passage_planning.errors import (
    OutstandingGeneration,
    PassageStorageError,
)
from bible_music.app.production_runs.errors import ProductionRunStorageError
from bible_music.domain.generation_progress import GenerationReport, Recording
from bible_music.domain.generation_request import GeneratedPerformance
from bible_music.domain.production_run import (
    Evidence,
    Generation,
    GenerationQuote,
    RequestPrice,
    RunLimits,
    Status,
)
from bible_music.domain.take import Take
from bible_music.domain.take_review import (
    EvidenceSource,
    ListenerObservation,
    TakeReview,
)
from bible_music.domain.usd import USD
from bible_music.storage_adapter.production_deletion import SqliteProductionDeletion
from bible_music.storage_adapter.production_runs import SqliteProductionRuns
from bible_music.storage_adapter.take_reviews import SqliteTakeReviewStore
from bible_music.storage_adapter.takes import SqliteTakeStore
from bible_music.storage_adapter.wavpack import WavPackCodec
from tests.fixtures.approved_song import (
    SONG,
    TERMINAL,
    ledger_for_approval,
    rendered,
)
from tests.fixtures.money import dollars

pytestmark = [pytest.mark.component, pytest.mark.q1]


@pytest.mark.parametrize(
    "evidence", [Evidence(Status.ACCEPTED), Evidence(Status.SETTLED, charge=USD(0))]
)
def test_accepted_work_protects_the_plan_until_the_final_results_are_known(
    evidence: Evidence,
    connection: Connection,
) -> None:
    ledger = ledger_for_approval(connection)
    deletion = SqliteProductionDeletion(lambda: nullcontext(connection))
    plan = SONG.plan_revision
    assert ledger.run_for_plan(plan) is None
    confirmation = plan_deletion_confirmation(
        plan, deletion.preview_passage_plan_deletion(plan)
    )
    limits = RunLimits(USD(0), 1, 0)
    work = Generation(SONG, 1)
    run = ledger.admit(
        GenerationQuote(rendered(), work, RequestPrice(USD(0))), limits, "one"
    )
    assert ledger.run_for_plan(plan) == run
    assert run.limits == limits and run.attempts[SONG].held == 1
    with pytest.raises(OutstandingGeneration, match="generation") as blocked:
        deletion.delete_passage_plan(plan, confirmation)
    assert blocked.value.source_start == 7
    ledger.record(run.run_id, "one", evidence)
    with pytest.raises(PassageStorageError, match="generation"):
        deletion.preview_passage_plan_deletion(plan)
    ledger.record_progress(run.run_id, "one", GenerationReport(None, ()))
    assert ledger.progress(run.run_id, "one").recordings == ()
    with pytest.raises(ValueError, match="Insufficient attempts"):
        ledger.admit(
            GenerationQuote(rendered(), work, RequestPrice(USD(0))),
            limits,
            "two",
        )
    deletion.delete_passage_plan(plan, confirmation)
    assert ledger.run_for_plan(plan) is None


def test_deletion_waits_for_the_last_pending_recording(connection: Connection) -> None:
    ledger = ledger_for_approval(connection)
    deletion = SqliteProductionDeletion(lambda: nullcontext(connection))
    plan = SONG.plan_revision
    confirmation = plan_deletion_confirmation(
        plan, deletion.preview_passage_plan_deletion(plan)
    )
    run = ledger.admit(
        GenerationQuote(rendered(), Generation(SONG, 2), RequestPrice(dollars("3"))),
        RunLimits(dollars("5"), 2, 0),
        "pair",
    )
    key = run.run_id, "pair"
    ledger.record_progress(
        *key,
        GenerationReport(Evidence(Status.SETTLED, "job", dollars("1.75")), ("b", "a")),
    )
    with pytest.raises(OutstandingGeneration, match="generation") as blocked:
        deletion.delete_passage_plan(plan, confirmation)
    assert blocked.value.source_start == 7

    ledger.mark_unavailable(*key, "b", "Download expired.")
    assert ledger.progress(*key).pending == ("a",)
    with pytest.raises(OutstandingGeneration, match="generation"):
        deletion.delete_passage_plan(plan, confirmation)
    ledger.mark_unavailable(*key, "a", "Provider removed it.")
    deletion.delete_passage_plan(plan, confirmation)
    with pytest.raises(ProductionRunStorageError, match="unavailable"):
        ledger.progress(*key)


def register(connection: Connection, run_id: str, result: str) -> str:
    wav = (
        Path(__file__).parents[2] / "fixtures/replays/terminal-chorus/take.wav"
    ).read_bytes()
    takes = SqliteTakeStore(lambda: nullcontext(connection), WavPackCodec())
    return takes.register_generated_take(
        run_id,
        "pair",
        Take.create(TERMINAL.revision, sha256(wav).hexdigest()),
        GeneratedPerformance(result, wav),
    )


@pytest.fixture
def saved_pair(connection: Connection) -> tuple[str, str, str]:
    ledger = ledger_for_approval(connection)
    run = ledger.admit(
        GenerationQuote(rendered(), Generation(SONG, 2), RequestPrice(USD(0))),
        RunLimits(USD(0), 2, 0),
        "pair",
        automatic_review=True,
    )
    ledger.record_progress(
        run.run_id,
        "pair",
        GenerationReport(Evidence(Status.SETTLED, charge=USD(0)), ("a", "b")),
    )
    return (
        run.run_id,
        register(connection, run.run_id, "a"),
        register(connection, run.run_id, "b"),
    )


def test_deleting_a_take_prevents_replay_of_only_its_result(
    connection: Connection, saved_pair: tuple[str, str, str]
) -> None:
    run_id, first, second = saved_pair
    ledger = SqliteProductionRuns(lambda: nullcontext(connection))
    deletion = SqliteProductionDeletion(lambda: nullcontext(connection))
    deletion.delete_take(first)
    progress = ledger.progress(run_id, "pair")
    assert progress.recordings == (
        Recording("a", unavailable="Take deleted."),
        Recording("b", second),
    )
    assert not progress.outstanding
    with pytest.raises(RegistrationFailed, match="No matching generation slot"):
        register(connection, run_id, "a")
    assert register(connection, run_id, "b") == second


def test_deleting_the_plan_removes_generation_links(
    connection: Connection, saved_pair: tuple[str, str, str]
) -> None:
    run_id, first, second = saved_pair
    reopened = SqliteTakeStore(lambda: nullcontext(connection), WavPackCodec())
    assert reopened.generation_for_take(first) == (run_id, "pair", rendered())
    deletion = SqliteProductionDeletion(lambda: nullcontext(connection))
    plan = SONG.plan_revision
    deletion.delete_passage_plan(
        plan,
        plan_deletion_confirmation(plan, deletion.preview_passage_plan_deletion(plan)),
    )
    assert reopened.generation_for_take(first) is None
    assert reopened.generation_for_take(second) is None


def test_permanent_loss_lifts_plan_protection_even_when_results_were_never_known(
    connection: Connection,
) -> None:
    ledger = ledger_for_approval(connection)
    deletion = SqliteProductionDeletion(lambda: nullcontext(connection))
    plan = SONG.plan_revision
    confirmation = plan_deletion_confirmation(
        plan, deletion.preview_passage_plan_deletion(plan)
    )
    run = ledger.admit(
        GenerationQuote(rendered(), Generation(SONG, 1), RequestPrice(USD(0))),
        RunLimits(USD(0), 1, 0),
        "one",
    )
    ledger.record_progress(
        run.run_id,
        "one",
        GenerationReport(Evidence(Status.ACCEPTED, "job"), delivery_loss="Deleted."),
    )
    deletion.delete_passage_plan(plan, confirmation)
    assert ledger.get(run.run_id).attempts[SONG].remaining == 0


def test_deleting_a_take_during_listening_cannot_resurrect_its_evidence(
    connection: Connection, saved_pair: tuple[str, str, str]
) -> None:
    _, first, second = saved_pair
    reviews = SqliteTakeReviewStore(lambda: nullcontext(connection))
    original, other = reviews.pending_originals()
    assert (original.take_id, other.take_id) == (first, second)
    takes = SqliteTakeStore(lambda: nullcontext(connection), WavPackCodec())
    take, approval = takes.load(original)
    observation = ListenerObservation(original, "local", EvidenceSource.FULL_MIX, ())
    late = TakeReview.create(take, approval, observation)
    SqliteProductionDeletion(lambda: nullcontext(connection)).delete_take(first)
    assert not reviews.complete_automatic_review(late)
    assert reviews.find(late.review_id) is None
    assert reviews.pending_originals() == (other,)
