from contextlib import nullcontext
from dataclasses import replace
from hashlib import sha256
from pathlib import Path
from sqlite3 import Connection, IntegrityError

import pytest

from bible_music.app.arranging.errors import ArrangementStorageError
from bible_music.app.deletion_impact import plan_deletion_confirmation
from bible_music.app.generation.errors import RegistrationFailed
from bible_music.app.passage_planning.errors import (
    OutstandingGeneration,
    PassageStorageError,
)
from bible_music.app.production_runs.errors import ProductionRunStorageError
from bible_music.app.take_review.errors import TakeReviewStorageError
from bible_music.domain.arrangement import (
    Arrangement,
    LyricPlacement,
    RefrainPlacement,
    ScriptureEcho,
)
from bible_music.domain.creative_direction import (
    Authority,
    Direction,
    Latitude,
    ProducerBrief,
    Structure,
    Treatment,
)
from bible_music.domain.generation_progress import GenerationReport, Recording
from bible_music.domain.generation_request import (
    GeneratedPerformance,
    GenerationRequest,
    GeneratorIdentity,
)
from bible_music.domain.production_run import (
    Evidence,
    Generation,
    GenerationQuote,
    PriceBasis,
    ProductionRun,
    RequestPrice,
    RunLimits,
    Status,
)
from bible_music.domain.scripture import (
    PassagePlanRevision,
    ScriptureRange,
    SongPassage,
)
from bible_music.domain.take import Take
from bible_music.domain.usd import USD
from bible_music.storage_adapter.arrangements import SqliteArrangementStore
from bible_music.storage_adapter.passages import SqlitePassageStore
from bible_music.storage_adapter.preferences import SqlitePreferences
from bible_music.storage_adapter.production_deletion import SqliteProductionDeletion
from bible_music.storage_adapter.production_runs import SqliteProductionRuns
from bible_music.storage_adapter.sqlite import initialize_schema
from bible_music.storage_adapter.takes import SqliteTakeStore
from bible_music.storage_adapter.wavpack import WavPackCodec

pytestmark = [pytest.mark.component, pytest.mark.q1]

SONG = SongPassage(PassagePlanRevision("plan", "2"), ScriptureRange("edition", 7, 10))
WORDS = ("Remember", "these", "words.")


@pytest.fixture
def store(connection: Connection) -> SqliteArrangementStore:
    initialize_schema(connection)
    connection.executescript("""
        INSERT INTO passage_plans VALUES (
            'plan', '2', 'edition', 'Song 1:1–2', 5, 10, 'SENTENCE', 1,
            'Synthetic', '1 Sing now. 2 Remember these words.',
            '[["Sing", "Song 1:1", "OTHER", false],
              ["now.", "Song 1:1", "SENTENCE", true],
              ["Remember", "Song 1:2", "OTHER", false],
              ["these", "Song 1:2", "OTHER", false],
              ["words.", "Song 1:2", "SENTENCE", true]]'
        );
        INSERT INTO planned_song_passages VALUES
            ('plan', '2', 5, 7, 'SENTENCE', 1, 1),
            ('plan', '2', 7, 10, 'SENTENCE', 1, 0);
        """)
    return SqliteArrangementStore(lambda: nullcontext(connection))


def test_artist_receives_the_saved_wording_of_only_the_selected_song(
    store: SqliteArrangementStore,
) -> None:
    assert store.song_words(SONG) == WORDS


def test_cannot_arrange_a_subrange_that_was_never_approved(
    store: SqliteArrangementStore,
) -> None:
    unknown = SongPassage(SONG.plan_revision, ScriptureRange("edition", 7, 9))
    with pytest.raises(KeyError):
        store.song_words(unknown)


@pytest.fixture
def terminal() -> Arrangement:
    brief = ProducerBrief(
        structure=Direction(Authority.FIXED, Structure.TERMINAL.value),
        genre=Direction(Authority.GUIDED, "Acoustic instruments"),
        prompt=Direction(Authority.FIXED, "  Gently,\nthen quietly.  "),
        latitude=Latitude.NARROW,
    )
    return Arrangement.create(
        "first",
        SONG,
        WORDS,
        (
            LyricPlacement("Verse", "Lead", ScriptureRange("edition", 7, 9)),
            LyricPlacement("Chorus", "Everyone", ScriptureRange("edition", 9, 10)),
        ),
        Treatment(brief, Structure.TERMINAL, "Folk", "  Gently,\nthen quietly.  "),
    )


def test_workspace_reopens_the_original_directions_and_the_treatment_fixed_by_prompt(
    store: SqliteArrangementStore, terminal: Arrangement, connection: Connection
) -> None:
    prompt = "  Genre: Jazz\nStructure: Single terminal chorus\n\u00a0Keep the tempo.  "
    brief = ProducerBrief(
        structure=Direction(Authority.DELEGATED),
        genre=Direction(Authority.GUIDED, "Let EDM lead"),
        prompt=Direction(Authority.FIXED, prompt),
        latitude=Latitude.WIDE,
    )
    approved = replace(
        terminal, treatment=Treatment(brief, Structure.TERMINAL, "Jazz", prompt)
    )
    store.save_arrangement(approved)
    reopened = SqliteArrangementStore(lambda: nullcontext(connection))
    assert reopened.latest_arrangement(SONG) == approved


def test_a_take_keeps_the_performed_revision_after_a_later_approval(
    store: SqliteArrangementStore, terminal: Arrangement, connection: Connection
) -> None:
    store.save_arrangement(terminal)
    wav = (
        Path(__file__).parents[2] / "fixtures/replays/terminal-chorus/take.wav"
    ).read_bytes()
    take = Take.create(terminal.revision, sha256(wav).hexdigest())
    takes = SqliteTakeStore(lambda: nullcontext(connection), WavPackCodec())
    takes.register_take(take, wav)

    later = replace(
        terminal,
        revision=replace(terminal.revision, revision="second"),
        treatment=replace(terminal.treatment, genre="Acoustic gospel"),
    )
    store.save_arrangement(later)

    assert store.latest_arrangement(SONG) == later
    assert takes.load(take.original_audio.ref) == (take, terminal)


def test_workspace_rejects_a_revision_without_a_treatment(
    store: SqliteArrangementStore, terminal: Arrangement, connection: Connection
) -> None:
    store.save_arrangement(terminal)
    with pytest.raises(IntegrityError):
        connection.execute("UPDATE arrangement_revisions SET structure = NULL")


def test_later_approval_restores_the_custom_refrain_on_its_exact_song(
    store: SqliteArrangementStore,
    terminal: Arrangement,
) -> None:
    store.save_arrangement(terminal)
    brief = ProducerBrief(
        Direction(Authority.FIXED, Structure.REFRAIN.value),
        Direction(Authority.DELEGATED),
        Direction(Authority.GUIDED, "Use a gentle tempo"),
        Latitude.WIDE,
        "We sing together!",
    )
    next_arrangement = Arrangement.create(
        "second",
        SONG,
        WORDS,
        (
            LyricPlacement("Verse", "Lead", SONG.scripture),
            RefrainPlacement("Refrain", "Choir", "We sing together!"),
        ),
        Treatment(brief, Structure.REFRAIN, "Gospel", "A gentle tempo"),
    )
    store.save_arrangement(next_arrangement)
    assert store.latest_arrangement(SONG) == next_arrangement
    assert (
        store.latest_arrangement(
            SongPassage(SONG.plan_revision, ScriptureRange("edition", 5, 7))
        )
        is None
    )


def test_approval_preserves_echo_and_overlap_references(
    store: SqliteArrangementStore, terminal: Arrangement
) -> None:
    verse, chorus = terminal.placements
    echo = LyricPlacement(
        "Verse", "Harmony", ScriptureRange("edition", 8, 9), ScriptureEcho(0), 0
    )
    arrangement = Arrangement.create(
        "first", SONG, WORDS, (verse, echo, chorus), terminal.treatment
    )
    store.save_arrangement(arrangement)
    assert store.latest_arrangement(SONG) == arrangement


@pytest.mark.parametrize("first_word", ["Forget", "Sing"])
def test_cannot_approve_different_words_on_the_same_song(
    store: SqliteArrangementStore, terminal: Arrangement, first_word: str
) -> None:
    stale = Arrangement.create(
        "1",
        SONG,
        (first_word, "these", "words."),
        terminal.placements,
        terminal.treatment,
    )
    with pytest.raises(ArrangementStorageError, match="words"):
        store.save_arrangement(stale)
    assert store.latest_arrangement(SONG) is None


def test_a_failed_approval_preserves_the_previous_approval_and_allows_store_retry(
    store: SqliteArrangementStore, terminal: Arrangement, connection: Connection
) -> None:
    store.save_arrangement(terminal)
    later = replace(terminal, revision=replace(terminal.revision, revision="second"))
    connection.execute("""
        CREATE TRIGGER reject_approval BEFORE INSERT ON approved_arrangements
        BEGIN SELECT RAISE(ABORT, 'Cannot record approval'); END
        """)
    with pytest.raises(ArrangementStorageError, match="save"):
        store.save_arrangement(later)
    assert store.latest_arrangement(SONG) == terminal

    connection.execute("DROP TRIGGER reject_approval")
    store.save_arrangement(later)
    assert store.latest_arrangement(SONG) == later


def test_the_store_rejects_duplicate_approval_of_a_saved_revision(
    store: SqliteArrangementStore, terminal: Arrangement
) -> None:
    store.save_arrangement(terminal)
    with pytest.raises(ArrangementStorageError, match="save"):
        store.save_arrangement(terminal)
    assert store.latest_arrangement(SONG) == terminal


def test_read_failures_report_an_unavailable_workspace(connection: Connection) -> None:
    unavailable = SqliteArrangementStore(lambda: nullcontext(connection))
    with pytest.raises(ArrangementStorageError, match="read"):
        unavailable.song_words(SONG)
    with pytest.raises(ArrangementStorageError, match="read"):
        unavailable.latest_arrangement(SONG)


def test_an_approval_brings_the_source_passage_to_the_top(
    store: SqliteArrangementStore, terminal: Arrangement, connection: Connection
) -> None:
    connection.executescript("""
        INSERT INTO passage_plans VALUES (
            'new-plan', '1', 'edition', 'Song 2:1', 0, 1, 'SENTENCE', 1,
            'Synthetic', '1 Rejoice.', '[["Rejoice.", "Song 2:1", "SENTENCE", true]]'
        );
        INSERT INTO planned_song_passages VALUES
            ('new-plan', '1', 0, 1, 'SENTENCE', 1, 0);
        """)
    plans = SqlitePassageStore(lambda: nullcontext(connection))
    assert plans.list_passages()[0][0].plan_id == "new-plan"
    store.save_arrangement(terminal)
    assert plans.list_passages()[0][0].plan_id == "plan"


@pytest.mark.parametrize(
    "damage",
    (
        "UPDATE arrangement_revisions SET structure_authority = 'UNKNOWN'",
        "UPDATE arrangement_revisions SET scripture_words = 'null'",
        "DELETE FROM arrangement_placements WHERE position = 0",
    ),
    ids=("unknown-authority", "missing-words", "incomplete-coverage"),
)
def test_invalid_saved_approval_reports_an_unreadable_arrangement(
    store: SqliteArrangementStore,
    terminal: Arrangement,
    connection: Connection,
    damage: str,
) -> None:
    store.save_arrangement(terminal)
    connection.execute(damage)
    with pytest.raises(ArrangementStorageError, match="read"):
        store.latest_arrangement(SONG)


def rendered(approval: Arrangement) -> GenerationRequest:
    return GenerationRequest(
        approval.revision,
        GeneratorIdentity("service", "Studio", "v2"),
        "[Verse]\nRemember these\n[Chorus]\nwords.",
        approval.treatment.prompt,
        "Voices · lead and choir",
    )


@pytest.mark.parametrize(
    "evidence", [Evidence(Status.ACCEPTED), Evidence(Status.SETTLED, charge=USD(0))]
)
def test_accepted_work_protects_the_plan_until_the_final_results_are_known(
    evidence: Evidence,
    connection: Connection,
    store: SqliteArrangementStore,
    terminal: Arrangement,
) -> None:
    store.save_arrangement(terminal)
    ledger = SqliteProductionRuns(lambda: nullcontext(connection))
    deletion = SqliteProductionDeletion(lambda: nullcontext(connection))
    plan = SONG.plan_revision
    assert ledger.run_for_plan(plan) is None
    confirmation = plan_deletion_confirmation(
        plan, deletion.preview_passage_plan_deletion(plan)
    )
    limits = RunLimits(USD(0), 1, 0)
    work = Generation(SONG, 1)
    run = ledger.admit(
        GenerationQuote(rendered(terminal), work, RequestPrice(USD(0))), limits, "one"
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
            GenerationQuote(rendered(terminal), work, RequestPrice(USD(0))),
            limits,
            "two",
        )
    deletion.delete_passage_plan(plan, confirmation)
    assert ledger.run_for_plan(plan) is None


def test_refusals_leave_the_plan_free_to_start_its_first_run(
    connection: Connection, store: SqliteArrangementStore, terminal: Arrangement
) -> None:
    ledger = SqliteProductionRuns(lambda: nullcontext(connection))
    work = Generation(SONG, 1)
    limits = RunLimits(USD(0), 2, 0)
    with pytest.raises(ValueError, match="latest approved"):
        ledger.admit(
            GenerationQuote(rendered(terminal), work, RequestPrice(USD(0))),
            limits,
            "one",
        )
    store.save_arrangement(terminal)
    with pytest.raises(ValueError, match="latest approved"):
        ledger.admit(
            GenerationQuote(
                replace(
                    rendered(terminal),
                    approval=replace(terminal.revision, revision="stale"),
                ),
                work,
                RequestPrice(USD(0)),
            ),
            limits,
            "one",
        )
    connection.execute("UPDATE workspace_recording_limit SET limit_bytes = 0")
    with pytest.raises(ValueError, match="recording limit"):
        ledger.admit(
            GenerationQuote(rendered(terminal), work, RequestPrice(USD(0))),
            limits,
            "one",
        )
    assert ledger.run_for_plan(SONG.plan_revision) is None


def test_first_admission_uses_the_run_that_paid_for_planning(
    connection: Connection, store: SqliteArrangementStore, terminal: Arrangement
) -> None:
    ledger = SqliteProductionRuns(lambda: nullcontext(connection))
    run = ProductionRun.create(RunLimits(USD(1_000), 6, 1))
    ledger.add(run)
    for operation, amount in (("planning", 600), ("arranging", 100)):
        ledger.reserve_artist(run.run_id, operation, RequestPrice(USD(amount)))
    ledger.record(run.run_id, "planning", Evidence(Status.SETTLED, charge=USD(600)))
    store.save_arrangement(terminal)
    assert ledger.run_for_plan(
        plan=SONG.plan_revision, run_id=run.run_id
    ) == ledger.get(run.run_id)
    assert ledger.run_for_plan(SONG.plan_revision) is None
    limits = RunLimits(USD(1_000), 6, 0)
    quote = GenerationQuote(
        rendered(terminal), Generation(SONG, 2), RequestPrice(USD(301))
    )
    with pytest.raises(ValueError, match="budget"):
        ledger.admit(quote, limits, "pair", run_id=run.run_id)
    assert ledger.run_for_plan(SONG.plan_revision) is None
    assert ledger.get(run.run_id).available == USD(300)

    exact = replace(quote, price=RequestPrice(USD(300)))
    held = ledger.admit(exact, limits, operation_id="pair", run_id=run.run_id)
    assert held.run_id == run.run_id and held.limits == run.limits
    assert (held.spent, held.reserved, held.available) == (USD(600), USD(400), USD(0))
    assert ledger.run_for_plan(SONG.plan_revision) == held
    assert ledger.progress(run.run_id, "pair").request == quote.request


def test_a_run_that_has_already_generated_cannot_fund_another_plan(
    connection: Connection, store: SqliteArrangementStore, terminal: Arrangement
) -> None:
    store.save_arrangement(terminal)
    ledger = SqliteProductionRuns(lambda: nullcontext(connection))
    quote = GenerationQuote(
        rendered(terminal), Generation(SONG, 1), RequestPrice(USD(0))
    )
    run = ledger.admit(quote, RunLimits(USD(0), 2, 0), "first")
    other = PassagePlanRevision("plan", "3")
    with pytest.raises(ValueError, match="another passage plan"):
        ledger.run_for_plan(other, run_id=run.run_id)


def test_an_unknown_run_cannot_silently_start_a_new_budget(
    connection: Connection, store: SqliteArrangementStore, terminal: Arrangement
) -> None:
    store.save_arrangement(terminal)
    ledger = SqliteProductionRuns(lambda: nullcontext(connection))
    quote = GenerationQuote(
        rendered(terminal), Generation(SONG, 1), RequestPrice(USD(50))
    )
    with pytest.raises(KeyError, match="unknown"):
        ledger.admit(quote, RunLimits(USD(50), 1, 0), "first", run_id="unknown")
    assert ledger.run_for_plan(SONG.plan_revision) is None


def test_a_plan_cannot_switch_budgets_even_when_the_limits_match(
    connection: Connection, store: SqliteArrangementStore, terminal: Arrangement
) -> None:
    store.save_arrangement(terminal)
    ledger = SqliteProductionRuns(lambda: nullcontext(connection))
    limits = RunLimits(USD(100), 2, 0)
    # A run ID establishes identity regardless of how the IDs sort.
    lower, chosen, higher = sorted(
        (ProductionRun.create(limits) for _ in range(3)), key=lambda run: run.run_id
    )
    for run in (lower, chosen, higher):
        ledger.add(run)
    quote = GenerationQuote(
        rendered(terminal), Generation(SONG, 1), RequestPrice(USD(50))
    )
    original = ledger.admit(quote, limits, "first", run_id=chosen.run_id)
    for other in (lower, higher):
        with pytest.raises(ValueError, match="different run"):
            ledger.admit(quote, limits, "second", run_id=other.run_id)
        assert ledger.get(other.run_id) == other
    assert ledger.get(original.run_id) == original
    resumed = ledger.admit(quote, limits, "second", run_id=original.run_id)
    assert resumed.run_id == original.run_id and resumed.available == USD(0)


def test_reopening_the_run_cannot_reset_limits_or_resubmit_the_same_operation(
    connection: Connection, store: SqliteArrangementStore, terminal: Arrangement
) -> None:
    store.save_arrangement(terminal)
    ledger = SqliteProductionRuns(lambda: nullcontext(connection))
    work = Generation(SONG, 1)
    limits = RunLimits(USD(0), 2, 0)
    quote = GenerationQuote(rendered(terminal), work, RequestPrice(USD(0)))
    original = ledger.admit(quote, limits, "one")
    with pytest.raises(ValueError, match="already recorded"):
        ledger.admit(quote, limits, "one")
    for changed_limit in (1, 3):
        with pytest.raises(ValueError, match="limits"):
            ledger.admit(quote, replace(limits, attempts_per_song=changed_limit), "two")
    resumed = ledger.admit(quote, limits, "two")
    assert resumed.run_id == original.run_id
    assert resumed.attempts[SONG].held == 2


def test_admission_saves_the_rendered_request_before_a_recording_exists(
    connection: Connection, store: SqliteArrangementStore, terminal: Arrangement
) -> None:
    third = replace(terminal, revision=replace(terminal.revision, revision="3"))
    store.save_arrangement(third)
    ledger = SqliteProductionRuns(lambda: nullcontext(connection))
    request = replace(rendered(third), lead_vocal="alto")
    run = ledger.admit(
        GenerationQuote(request, Generation(SONG, 1), RequestPrice(USD(0))),
        RunLimits(USD(0), 2, 0),
        "one",
    )
    assert ledger.progress(run.run_id, "one").request == request
    assert not connection.in_transaction
    row = connection.execute(
        """
        SELECT arrangement_id, arrangement_revision, provider, generator, model, lyrics, prompt, settings
        FROM generation_requests WHERE run_id = ? AND operation_id = 'one'
    """,
        (run.run_id,),
    ).fetchone()
    assert tuple(row) == (
        third.revision.arrangement_id,
        "3",
        "service",
        "Studio",
        "v2",
        "[Verse]\nRemember these\n[Chorus]\nwords.",
        "  Gently,\nthen quietly.  ",
        "Voices · lead and choir",
    )
    assert run.operation("one").reservation.work == Generation(SONG, 1)


@pytest.mark.parametrize("started", [False, True], ids=["new run", "after planning"])
def test_request_persistence_failure_rolls_back_the_first_reservation(
    started: bool,
    connection: Connection,
    store: SqliteArrangementStore,
    terminal: Arrangement,
) -> None:
    store.save_arrangement(terminal)
    ledger = SqliteProductionRuns(lambda: nullcontext(connection))
    limits = RunLimits(USD(100), 1, 0)
    run_id = None
    if started:
        run = ProductionRun.create(limits)
        ledger.add(run)
        run_id = run.run_id
        planning = ledger.reserve_artist(run_id, "planning", RequestPrice(USD(30)))
    quote = GenerationQuote(
        rendered(terminal), Generation(SONG, 1), RequestPrice(USD(70))
    )
    connection.execute("""
        CREATE TRIGGER reject_request BEFORE INSERT ON generation_requests
        BEGIN SELECT RAISE(ABORT, 'Cannot save generation request'); END
    """)
    with pytest.raises(ProductionRunStorageError):
        ledger.admit(quote, limits, "one", run_id=run_id)
    assert ledger.run_for_plan(SONG.plan_revision) is None
    if run_id is not None:
        assert ledger.get(run_id) == planning
    connection.execute("DROP TRIGGER reject_request")
    held = ledger.admit(quote, limits, "one", run_id=run_id)
    assert ledger.progress(held.run_id, "one").operation == held.operation("one")


def test_registration_links_only_the_requested_revision_even_after_another_approval(
    connection: Connection, store: SqliteArrangementStore, terminal: Arrangement
) -> None:
    third = replace(terminal, revision=replace(terminal.revision, revision="3"))
    fourth = replace(terminal, revision=replace(terminal.revision, revision="4"))
    store.save_arrangement(third)
    ledger = SqliteProductionRuns(lambda: nullcontext(connection))
    request = rendered(third)
    run = ledger.admit(
        GenerationQuote(request, Generation(SONG, 1), RequestPrice(USD(0))),
        RunLimits(USD(0), 2, 0),
        "one",
    )
    store.save_arrangement(fourth)
    ledger.record_progress(
        run.run_id, "one", GenerationReport(Evidence(Status.ACCEPTED), ("local",))
    )
    wav = (
        Path(__file__).parents[2] / "fixtures/replays/terminal-chorus/take.wav"
    ).read_bytes()
    takes = SqliteTakeStore(lambda: nullcontext(connection), WavPackCodec())
    wrong = Take.create(fourth.revision, sha256(wav).hexdigest())
    with pytest.raises(RegistrationFailed, match="No matching generation slot"):
        takes.register_generated_take(
            run.run_id, "one", wrong, GeneratedPerformance("local", wav)
        )
    assert takes.list_take_ids_for_song_passage(SONG) == ()
    take = Take.create(third.revision, sha256(wav).hexdigest())
    takes.register_generated_take(
        run.run_id, "one", take, GeneratedPerformance("local", wav)
    )
    reopened = SqliteTakeStore(lambda: nullcontext(connection), WavPackCodec())
    assert reopened.load(take.original_audio.ref) == (take, third)
    assert reopened.generation_for_take(take.original_audio.ref.take_id) == (
        run.run_id,
        "one",
        request,
    )
    assert store.latest_arrangement(SONG) == fourth
    deletion = SqliteProductionDeletion(lambda: nullcontext(connection))
    plan = SONG.plan_revision
    deletion.delete_passage_plan(
        plan,
        plan_deletion_confirmation(plan, deletion.preview_passage_plan_deletion(plan)),
    )
    assert reopened.generation_for_take(take.original_audio.ref.take_id) is None


def test_damaged_generation_input_is_reported_instead_of_an_absent_request(
    connection: Connection, store: SqliteArrangementStore, terminal: Arrangement
) -> None:
    store.save_arrangement(terminal)
    ledger = SqliteProductionRuns(lambda: nullcontext(connection))
    run = ledger.admit(
        GenerationQuote(rendered(terminal), Generation(SONG, 1), RequestPrice(USD(0))),
        RunLimits(USD(0), 1, 0),
        "one",
    )
    ledger.record_progress(
        run.run_id, "one", GenerationReport(Evidence(Status.ACCEPTED), ("local",))
    )
    takes = SqliteTakeStore(lambda: nullcontext(connection), WavPackCodec())
    wav = (
        Path(__file__).parents[2] / "fixtures/replays/terminal-chorus/take.wav"
    ).read_bytes()
    take = Take.create(terminal.revision, sha256(wav).hexdigest())
    takes.register_generated_take(
        run.run_id, "one", take, GeneratedPerformance("local", wav)
    )
    connection.execute("UPDATE generation_requests SET lyrics = ''")
    with pytest.raises(
        TakeReviewStorageError, match="Could not read the generation request"
    ):
        takes.generation_for_take(take.original_audio.ref.take_id)


def test_reprocessing_results_in_reverse_order_preserves_both_originals(
    connection: Connection, store: SqliteArrangementStore, terminal: Arrangement
) -> None:
    store.save_arrangement(terminal)
    ledger = SqliteProductionRuns(lambda: nullcontext(connection))
    request = rendered(terminal)
    run = ledger.admit(
        GenerationQuote(request, Generation(SONG, 2), RequestPrice(USD(0))),
        RunLimits(USD(0), 3, 0),
        "pair",
    )
    wav = (
        Path(__file__).parents[2] / "fixtures/replays/terminal-chorus/take.wav"
    ).read_bytes()

    def register(result: str, operation: str = "pair") -> str:
        takes = SqliteTakeStore(lambda: nullcontext(connection), WavPackCodec())
        take = Take.create(terminal.revision, sha256(wav).hexdigest())
        return takes.register_generated_take(
            run.run_id, operation, take, GeneratedPerformance(result, wav)
        )

    with pytest.raises(RegistrationFailed, match="No matching generation slot"):
        register("a")
    ledger.record_progress(
        run.run_id, "pair", GenerationReport(Evidence(Status.ACCEPTED), ("a", "b"))
    )
    with pytest.raises(RegistrationFailed, match="No matching generation slot"):
        register("unreported")
    first = register("a")
    second = register("b")
    assert first != second
    ledger.record(run.run_id, "pair", Evidence(Status.SETTLED, charge=USD(0)))

    class UnexpectedCodec:
        def encode(self, wav: bytes) -> bytes:
            raise AssertionError("Replaying a saved result should skip encoding.")

        def decode(self, payload: bytes) -> bytes:
            raise AssertionError("Replaying a saved result should skip decoding.")

    replay = SqliteTakeStore(lambda: nullcontext(connection), UnexpectedCodec())
    assert (
        replay.register_generated_take(
            run.run_id,
            "pair",
            Take.create(terminal.revision, sha256(wav).hexdigest()),
            GeneratedPerformance("b", wav),
        )
        == second
    )
    assert register("a") == first
    with pytest.raises(RegistrationFailed, match="No matching generation slot"):
        register("extra")
    takes = SqliteTakeStore(lambda: nullcontext(connection), WavPackCodec())
    assert set(takes.list_take_ids_for_song_passage(SONG)) == {first, second}
    for identity in (first, second):
        assert takes.generation_for_take(identity) == (run.run_id, "pair", request)
    ledger.admit(
        GenerationQuote(request, Generation(SONG, 1), RequestPrice(USD(0))),
        RunLimits(USD(0), 3, 0),
        "another",
    )
    ledger.record_progress(
        run.run_id, "another", GenerationReport(Evidence(Status.ACCEPTED), ("a",))
    )
    assert register("a", "another") not in {first, second}

    deletion = SqliteProductionDeletion(lambda: nullcontext(connection))
    deletion.delete_take(first)
    progress = ledger.progress(run.run_id, "pair")
    assert progress.recordings == (
        Recording("a", unavailable="Take deleted."),
        Recording("b", second),
    )
    assert not progress.outstanding
    with pytest.raises(RegistrationFailed, match="No matching generation slot"):
        register("a")
    assert register("b") == second


def test_a_known_job_and_results_survive_separately_from_retrieval(
    connection: Connection, store: SqliteArrangementStore, terminal: Arrangement
) -> None:
    store.save_arrangement(terminal)
    ledger = SqliteProductionRuns(lambda: nullcontext(connection))
    request = rendered(terminal)
    deletion = SqliteProductionDeletion(lambda: nullcontext(connection))
    plan = SONG.plan_revision
    confirmation = plan_deletion_confirmation(
        plan, deletion.preview_passage_plan_deletion(plan)
    )
    run = ledger.admit(
        GenerationQuote(request, Generation(SONG, 2), RequestPrice(USD(3_000))),
        RunLimits(USD(5_000), 2, 0),
        "pair",
    )
    key = run.run_id, "pair"
    assert ledger.progress(*key).request == request
    ledger.record_progress(*key, GenerationReport(Evidence(Status.ACCEPTED, "job")))
    reopened = SqliteProductionRuns(lambda: nullcontext(connection))
    job = reopened.progress(*key)
    assert job.recordings is None
    assert job.operation.evidence == Evidence(Status.ACCEPTED, "job")
    assert job.operation.calculated == USD(3_000)

    report = GenerationReport(Evidence(Status.SETTLED, charge=USD(1_750)), ("b", "a"))
    response = reopened.record_progress(*key, report)
    assert response.recordings == (Recording("b"), Recording("a"))
    assert ledger.generations(SONG) == (response,)
    assert ledger.get(run.run_id).spent == USD(1_750)
    assert response.operation.evidence == Evidence(Status.SETTLED, "job", USD(1_750))
    assert ledger.progress(*key) == response
    assert ledger.record_progress(*key, report) == response
    with pytest.raises(OutstandingGeneration, match="generation") as blocked:
        deletion.delete_passage_plan(plan, confirmation)
    assert blocked.value.source_start == 7

    ledger.mark_unavailable(*key, "b", "Download expired.")
    assert ledger.progress(*key).pending == ("a",)
    ledger.mark_unavailable(*key, "a", "Provider removed it.")
    assert ledger.progress(*key).recordings == (
        Recording("b", unavailable="Download expired."),
        Recording("a", unavailable="Provider removed it."),
    )
    deletion.delete_passage_plan(plan, confirmation)
    with pytest.raises(ProductionRunStorageError, match="unavailable"):
        ledger.progress(*key)


@pytest.mark.parametrize(
    ("constraint", "restore", "message"),
    [
        (
            "PRAGMA max_page_count = 1",
            "PRAGMA max_page_count = 10000",
            "Free disk space",
        ),
        (
            "PRAGMA query_only = ON",
            "PRAGMA query_only = OFF",
            "Could not register take",
        ),
        (
            """CREATE TRIGGER reject_audio BEFORE INSERT ON take_audio_revisions
             BEGIN SELECT RAISE(ABORT, 'Test write failure'); END""",
            "DROP TRIGGER reject_audio",
            "Could not register take",
        ),
    ],
    ids=["full-disk", "read-only", "rejected-recording"],
)
def test_failed_write_rolls_back_the_take_and_preserves_the_settled_result(
    connection: Connection,
    store: SqliteArrangementStore,
    terminal: Arrangement,
    constraint: str,
    restore: str,
    message: str,
) -> None:
    store.save_arrangement(terminal)
    ledger = SqliteProductionRuns(lambda: nullcontext(connection))
    run = ledger.admit(
        GenerationQuote(
            rendered(terminal), Generation(SONG, 1), RequestPrice(USD(3_000))
        ),
        RunLimits(USD(5_000), 1, 0),
        "solo",
    )
    key = run.run_id, "solo"
    settled = ledger.record_progress(
        *key, GenerationReport(Evidence(Status.SETTLED, "job", USD(1_750)), ("result",))
    )
    wav = (
        Path(__file__).parents[2] / "fixtures/replays/terminal-chorus/take.wav"
    ).read_bytes()
    performance = GeneratedPerformance("result", wav)
    take = Take.create(terminal.revision, sha256(wav).hexdigest())
    takes = SqliteTakeStore(lambda: nullcontext(connection), WavPackCodec())

    connection.execute(constraint)
    with pytest.raises(RegistrationFailed, match=message):
        takes.register_generated_take(*key, take, performance)
    assert takes.list_take_ids_for_song_passage(SONG) == ()
    assert ledger.progress(*key) == settled
    assert settled.pending == ("result",)

    connection.execute(restore)
    saved = takes.register_generated_take(*key, take, performance)
    assert takes.list_take_ids_for_song_passage(SONG) == (saved,)
    assert takes.read_audio(take.original_audio.ref) == wav
    assert not ledger.progress(*key).outstanding
    assert ledger.get(run.run_id).spent == USD(1_750)
    assert ledger.get(run.run_id).attempts[SONG].remaining == 0


def test_a_failed_result_write_preserves_the_job_and_calculated_spend(
    connection: Connection, store: SqliteArrangementStore, terminal: Arrangement
) -> None:
    store.save_arrangement(terminal)
    ledger = SqliteProductionRuns(lambda: nullcontext(connection))
    run = ledger.admit(
        GenerationQuote(
            rendered(terminal), Generation(SONG, 2), RequestPrice(USD(3_000))
        ),
        RunLimits(USD(3_000), 2, 0),
        "pair",
    )
    key = run.run_id, "pair"
    known = ledger.record_progress(
        *key, GenerationReport(Evidence(Status.ACCEPTED, "job"))
    )
    connection.execute("""
        CREATE TEMP TRIGGER interrupt_second BEFORE INSERT ON generation_results
        WHEN NEW.result_id = 'b' BEGIN SELECT RAISE(ABORT, 'disk full'); END
    """)
    finished = GenerationReport(Evidence(Status.SETTLED, charge=USD(1_750)), ("a", "b"))
    with pytest.raises(ProductionRunStorageError):
        ledger.record_progress(*key, finished)
    assert ledger.progress(*key) == known
    assert ledger.get(run.run_id).calculated == USD(3_000)
    connection.execute("DROP TRIGGER interrupt_second")
    assert ledger.record_progress(*key, finished).pending == ("a", "b")
    assert ledger.get(run.run_id).spent == USD(1_750)


def test_another_window_registers_the_same_result_while_the_first_encodes_it(
    connection: Connection, store: SqliteArrangementStore, terminal: Arrangement
) -> None:
    store.save_arrangement(terminal)
    ledger = SqliteProductionRuns(lambda: nullcontext(connection))
    run = ledger.admit(
        GenerationQuote(rendered(terminal), Generation(SONG, 1), RequestPrice(USD(0))),
        RunLimits(USD(0), 1, 0),
        "solo",
    )
    ledger.record_progress(
        run.run_id,
        "solo",
        GenerationReport(Evidence(Status.SETTLED, charge=USD(0)), ("a",)),
    )
    wav = (
        Path(__file__).parents[2] / "fixtures/replays/terminal-chorus/take.wav"
    ).read_bytes()
    audio = GeneratedPerformance("a", wav)
    winner = Take.create(terminal.revision, sha256(wav).hexdigest())
    second = SqliteTakeStore(lambda: nullcontext(connection), WavPackCodec())

    class ConcurrentCodec(WavPackCodec):
        def encode(self, wav: bytes) -> bytes:
            second.register_generated_take(run.run_id, "solo", winner, audio)
            return super().encode(wav)

    first = SqliteTakeStore(lambda: nullcontext(connection), ConcurrentCodec())
    candidate = Take.create(terminal.revision, sha256(wav).hexdigest())
    result = first.register_generated_take(run.run_id, "solo", candidate, audio)
    assert result == winner.original_audio.ref.take_id
    assert second.list_take_ids_for_song_passage(SONG) == (result,)


def test_preference_changed_during_preparation_prevents_admission(
    connection: Connection, store: SqliteArrangementStore, terminal: Arrangement
) -> None:
    store.save_arrangement(terminal)
    ledger = SqliteProductionRuns(lambda: nullcontext(connection))
    preferences = SqlitePreferences(lambda: nullcontext(connection))
    request = rendered(terminal)
    different = replace(request.generator, model="v3")
    preferences.save_preference(different)
    work = Generation(SONG, 2)
    limits = RunLimits(USD(90), 2, 0)
    with pytest.raises(ValueError, match="generator"):
        ledger.admit(
            GenerationQuote(request, work, RequestPrice(USD(90))), limits, "one"
        )
    assert ledger.run_for_plan(SONG.plan_revision) is None
    preferences.save_preference(request.generator)
    run = ledger.admit(
        GenerationQuote(request, work, RequestPrice(USD(90))), limits, "one"
    )
    assert run.reserved == USD(90) and run.attempts[SONG].held == 2


def test_paid_admission_rechecks_budget_slots_and_recording_room_together(
    connection: Connection, store: SqliteArrangementStore, terminal: Arrangement
) -> None:
    store.save_arrangement(terminal)
    ledger = SqliteProductionRuns(lambda: nullcontext(connection))
    limits = RunLimits(USD(134), 4, 0)
    quote = GenerationQuote(
        rendered(terminal), Generation(SONG, 2), RequestPrice(USD(90))
    )
    run = ledger.admit(quote, limits, "pair")
    ledger.record_progress(
        run.run_id,
        "pair",
        GenerationReport(Evidence(Status.SETTLED, charge=USD(45)), ()),
    )
    with pytest.raises(ValueError, match="budget"):
        ledger.admit(quote, limits, "next")
    with pytest.raises(ValueError, match="limits"):
        ledger.admit(quote, replace(limits, budget=USD(135)), "next")
    cheaper = replace(quote, price=RequestPrice(USD(89)))
    connection.execute("UPDATE workspace_recording_limit SET limit_bytes = 0")
    with pytest.raises(ValueError, match="recording limit"):
        ledger.admit(cheaper, limits, "next")
    unchanged = ledger.get(run.run_id)
    assert unchanged.available == USD(89) and unchanged.remaining_attempts(SONG) == 2
    connection.execute("UPDATE workspace_recording_limit SET limit_bytes = NULL")
    all_held = ledger.admit(cheaper, limits, "next")
    assert all_held.available == USD(0)
    assert all_held.remaining_attempts(SONG) == 0
    assert (all_held.spent, all_held.reserved) == (USD(45), USD(89))


def test_only_the_exact_admitted_pair_can_begin_submission_once_across_reopening(
    connection: Connection, store: SqliteArrangementStore, terminal: Arrangement
) -> None:
    store.save_arrangement(terminal)
    ledger = SqliteProductionRuns(lambda: nullcontext(connection))
    quote = GenerationQuote(
        rendered(terminal), Generation(SONG, 2), RequestPrice(USD(90_000_000))
    )
    limits = RunLimits(USD(180_000_000), 4, 0)
    run = ledger.admit(quote, limits, "pair")
    ledger.admit(quote, limits, "other")
    reopened = SqliteProductionRuns(lambda: nullcontext(connection))
    for changed in (
        replace(quote, price=RequestPrice(USD(90_000_001))),
        replace(quote, price=RequestPrice(USD(90_000_000), PriceBasis.ESTIMATE)),
        replace(quote, work=Generation(SONG, 1)),
        replace(quote, request=replace(quote.request, lyrics="Other words")),
    ):
        with pytest.raises(ValueError, match="quote"):
            reopened.begin_submission(run.run_id, "pair", changed)
    assert reopened.progress(run.run_id, "pair").operation.evidence == Evidence(
        Status.RESERVED
    )
    reopened.begin_submission(run.run_id, "pair", quote)
    assert reopened.progress(run.run_id, "other").operation.evidence == Evidence(
        Status.RESERVED
    )
    pending = reopened.progress(run.run_id, "pair")
    assert pending.operation.evidence == Evidence(Status.UNCERTAIN)
    assert pending.request == quote.request and pending.outstanding
    with pytest.raises(ValueError, match="fresh reservation"):
        reopened.begin_submission(run.run_id, "pair", quote)
    assert reopened.progress(run.run_id, "pair") == pending
    assert reopened.get(run.run_id).reserved == USD(180_000_000)
    assert reopened.get(run.run_id).attempts[SONG].held == 4
