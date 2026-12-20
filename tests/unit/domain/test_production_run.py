from dataclasses import FrozenInstanceError

import pytest

from bible_music.domain.arrangement import ArrangementRevision
from bible_music.domain.generation_request import GenerationRequest, GeneratorIdentity
from bible_music.domain.production_run import (
    ArtistRequest,
    Evidence,
    Generation,
    GenerationQuote,
    Listening,
    ProductionRun,
    RegionRepair,
    Reservation,
    RunLimits,
    Status,
    Usage,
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

pytestmark = [pytest.mark.unit, pytest.mark.q2]

SONG = SongPassage(PassagePlanRevision("plan", "1"), ScriptureRange("edition", 0, 6))
SPACE = WorkspaceRecordingStorage(RecordingLimit(None), 0, ())
LIMITS = RunLimits(1000, 6, 1)
REQUEST = GenerationRequest(
    ArrangementRevision("first", "1"),
    GeneratorIdentity("local", "voice"),
    "Sing",
    None,
    "Solo",
)
PAIR = Reservation("pair", 300, Generation(SONG, 2))


def test_hold_the_entire_quote_and_one_slot_per_choice() -> None:
    run = ProductionRun.create(LIMITS)
    held = run.reserve(PAIR, SPACE)
    assert held.run_id == run.run_id
    assert (held.spent_mills, held.reserved_mills, held.available_mills) == (
        0,
        300,
        700,
    )
    assert held.attempts == {SONG: Usage(6, used=0, held=2)}
    assert held.attempts[SONG].remaining == 4
    assert held.operations[0].reservation == PAIR


@pytest.mark.parametrize(
    ("choices", "maximum", "reason"), [(5, 1, "attempt"), (1, 701, "budget")]
)
def test_refuse_the_whole_request_if_either_limit_would_be_exceeded(
    choices: int, maximum: int, reason: str
) -> None:
    run = ProductionRun.create(LIMITS).reserve(PAIR, SPACE)
    with pytest.raises(ValueError, match=reason):
        run.reserve(Reservation("more", maximum, Generation(SONG, choices)), SPACE)
    assert run.available_mills == 700
    assert run.attempts[SONG].remaining == 4
    exact = run.reserve(Reservation("last", 700, Generation(SONG, 4)), SPACE)
    assert exact.available_mills == exact.attempts[SONG].remaining == 0


@pytest.mark.parametrize("value", [-1, True, 1.5, None])
def test_only_whole_nonnegative_amounts_and_counts_can_enter_the_ledger(
    value: int,
) -> None:
    for limits in ((value, 6, 1), (1000, value, 1), (1000, 6, value)):
        with pytest.raises(ValueError, match="whole"):
            RunLimits(*limits)
    with pytest.raises(ValueError, match="maximum"):
        Reservation("pair", value, Generation(SONG, 2))
    with pytest.raises(ValueError, match="choices"):
        Generation(SONG, value)


def test_free_generation_still_needs_at_least_one_attempt() -> None:
    with pytest.raises(ValueError, match="choices"):
        Generation(SONG, 0)
    run = ProductionRun.create(RunLimits(0, 1, 0))
    assert (
        run.reserve(Reservation("free", 0, Generation(SONG, 1)), SPACE).available_mills
        == 0
    )


def test_the_same_identity_never_grants_a_second_submission() -> None:
    run = ProductionRun.create(LIMITS).reserve(PAIR, SPACE)
    assert run.run_id and run.run_id != ProductionRun.create(LIMITS).run_id
    for request in (PAIR, Reservation("pair", 1, Generation(SONG, 1))):
        with pytest.raises(ValueError, match="already"):
            run.reserve(request, SPACE)
    with pytest.raises(ValueError, match="operation identity"):
        Reservation(" ", 1, Generation(SONG, 1))


def test_new_performances_need_at_least_one_byte_of_room() -> None:
    run = ProductionRun.create(LIMITS)
    for used in (10, 11):
        with pytest.raises(ValueError, match="recording limit"):
            run.reserve(PAIR, WorkspaceRecordingStorage(RecordingLimit(10), used, ()))
    held = run.reserve(PAIR, WorkspaceRecordingStorage(RecordingLimit(10), 9, ()))
    assert held.reserved_mills == 300


def test_confirmed_acceptance_spends_the_slots_and_final_charge_releases_the_difference() -> (
    None
):
    held = ProductionRun.create(LIMITS).reserve(PAIR, SPACE)
    accepted = held.record("pair", Evidence(Status.ACCEPTED, job_id="job-9"))
    assert accepted.attempts == {SONG: Usage(6, 2, 0)}
    assert accepted.reserved_mills == 300
    settled = accepted.record("pair", Evidence(Status.SETTLED, charge_mills=175))
    assert (settled.spent_mills, settled.reserved_mills, settled.available_mills) == (
        175,
        0,
        825,
    )
    assert settled.attempts == {SONG: Usage(6, 2, 0)}
    assert settled.operation("pair").evidence == Evidence(Status.SETTLED, "job-9", 175)
    assert settled.record("pair", Evidence(Status.SETTLED, charge_mills=175)) == settled


@pytest.mark.parametrize("charge", [None, -1, True, 0.5, 301])
def test_contradictory_charges_leave_the_full_reservation_intact(
    charge: int | None,
) -> None:
    held = ProductionRun.create(LIMITS).reserve(PAIR, SPACE)
    with pytest.raises(ValueError, match="charge"):
        held.record("pair", Evidence(Status.SETTLED, charge_mills=charge))
    assert held.reserved_mills == 300


def test_job_and_final_charge_cannot_be_replaced_by_later_evidence() -> None:
    held = ProductionRun.create(LIMITS).reserve(PAIR, SPACE)
    with pytest.raises(KeyError, match="absent"):
        held.record("absent", Evidence(Status.ACCEPTED))
    with pytest.raises(ValueError, match="job"):
        held.record("pair", Evidence(Status.ACCEPTED, " "))
    accepted = held.record("pair", Evidence(Status.ACCEPTED, "job"))
    assert accepted.record("pair", Evidence(Status.ACCEPTED, "job")) == accepted
    with pytest.raises(ValueError, match="job"):
        accepted.record("pair", Evidence(Status.ACCEPTED, "different"))
    settled = accepted.record("pair", Evidence(Status.SETTLED, charge_mills=300))
    assert settled.spent_mills == 300
    for change in (
        Evidence(Status.SETTLED, charge_mills=299),
        Evidence(Status.ACCEPTED),
    ):
        with pytest.raises(ValueError, match="final"):
            settled.record("pair", change)


@pytest.mark.parametrize("status", [Status.RESERVED, Status.ACCEPTED])
def test_only_settlement_can_carry_a_charge(status: Status) -> None:
    with pytest.raises(ValueError, match="charge"):
        Evidence(status, charge_mills=0)


def test_uncertain_work_retains_both_holds_until_confirmed_rejected() -> None:
    run = ProductionRun.create(LIMITS).reserve(PAIR, SPACE)
    pending = run.record("pair", Evidence(Status.UNCERTAIN))
    assert pending.available_mills == 700
    assert pending.attempts == {SONG: Usage(6, 0, 2)}
    released = pending.record("pair", Evidence(Status.REJECTED))
    assert released.available_mills == 1000
    assert released.attempts == {SONG: Usage(6, 0, 0)}
    assert released.record("pair", Evidence(Status.REJECTED)) == released
    with pytest.raises(ValueError, match="already"):
        released.reserve(PAIR, SPACE)
    with pytest.raises(ValueError, match="final"):
        released.record("pair", Evidence(Status.ACCEPTED))


def test_zero_charge_still_consumes_accepted_attempts() -> None:
    run = ProductionRun.create(LIMITS).reserve(PAIR, SPACE)
    confirmed = run.record("pair", Evidence(Status.ACCEPTED))
    for status in (Status.REJECTED, Status.UNCERTAIN, Status.RESERVED):
        with pytest.raises(ValueError, match="accepted"):
            confirmed.record("pair", Evidence(status))
    settled = confirmed.record("pair", Evidence(Status.SETTLED, charge_mills=0))
    assert settled.available_mills == 1000
    assert settled.attempts == {SONG: Usage(6, 2, 0)}


@pytest.mark.parametrize("status", [Status.UNCERTAIN, Status.RESERVED, Status.REJECTED])
def test_a_provider_job_is_evidence_of_acceptance(status: Status) -> None:
    with pytest.raises(ValueError, match="job"):
        Evidence(status, "job-42")


def test_at_capacity_artist_and_listener_use_only_budget_and_a_repair_uses_its_own_allowance() -> (
    None
):

    full = WorkspaceRecordingStorage(RecordingLimit(0), 5, ())
    run = ProductionRun.create(RunLimits(500, 0, 1))
    audio = AudioRevisionRef("take", "original")
    run = run.reserve(Reservation("proposal", 150, ArtistRequest()), full)
    run = run.reserve(Reservation("listen", 50, Listening(audio)), full)
    run = run.reserve(Reservation("edit", 200, RegionRepair(audio)), full)
    assert run.attempts == {}
    assert run.repairs == {"take": Usage(1, 0, 1)}
    assert run.available_mills == 100
    with pytest.raises(ValueError, match="budget"):
        run.reserve(Reservation("listen-again", 101, Listening(audio)), full)
    with pytest.raises(ValueError, match="repair"):
        run.reserve(
            Reservation("again", 100, RegionRepair(AudioRevisionRef("take", "child"))),
            full,
        )
    run = run.record("edit", Evidence(Status.ACCEPTED))
    assert run.repairs == {"take": Usage(1, 1, 0)}
    other = RegionRepair(AudioRevisionRef("other", "original"))
    run = run.reserve(Reservation("other", 100, other), full)
    assert run.repairs["other"] == Usage(1, 0, 1)
    assert (
        run.record("other", Evidence(Status.REJECTED)).repairs["other"].remaining == 1
    )


def test_attempts_belong_to_exact_song_passages_while_all_charges_share_the_run() -> (
    None
):
    original = SONG.plan_revision
    songs = (
        SONG,
        SongPassage(original, ScriptureRange("edition", 6, 9)),
        SongPassage(original, ScriptureRange("edition", 9, 13)),
    )
    run = ProductionRun.create(RunLimits(900, 2, 1))
    for i, song in enumerate(songs):
        run = run.reserve(Reservation(str(i), 300, Generation(song, 2)), SPACE)
    run = run.record("1", Evidence(Status.SETTLED, charge_mills=150))
    assert [op.reservation.operation_id for op in run.operations] == ["0", "1", "2"]
    assert run.attempts == {
        SONG: Usage(2, 0, 2),
        songs[1]: Usage(2, 2, 0),
        songs[2]: Usage(2, 0, 2),
    }
    assert run.available_mills == 150
    with pytest.raises(ValueError, match="attempt"):
        run.reserve(Reservation("extra", 1, Generation(songs[1], 1)), SPACE)


def test_invalid_run_or_operation_cannot_bypass_admission_on_restore() -> None:
    run = ProductionRun.create(LIMITS).reserve(PAIR, SPACE)
    with pytest.raises(ValueError, match="run identity"):
        ProductionRun.reconstitute(" ", LIMITS, ())
    with pytest.raises(ValueError, match="budget"):
        ProductionRun.reconstitute("restored", RunLimits(299, 6, 1), run.operations)
    with pytest.raises(ValueError, match="work"):
        Reservation("unknown", 100, None)
    with pytest.raises(ValueError, match="evidence"):
        run.record("pair", Evidence(Status.RESERVED))


def test_accepted_choices_accumulate_across_interleaved_work() -> None:

    run = ProductionRun.create(LIMITS).reserve(PAIR, SPACE)
    run = run.record("pair", Evidence(Status.ACCEPTED))
    run = run.reserve(Reservation("rearrange", 50, ArtistRequest()), SPACE)
    run = run.reserve(Reservation("second pair", 300, Generation(SONG, 2)), SPACE)
    run = run.record("second pair", Evidence(Status.SETTLED, charge_mills=230))
    assert run.attempts[SONG] == Usage(6, 4, 0)
    assert (run.available_mills, run.spent_mills) == (420, 230)


def test_ledger_values_cannot_be_changed_after_admission() -> None:

    audio = AudioRevisionRef("take", "1")
    run = ProductionRun.create(LIMITS).reserve(PAIR, SPACE)
    assert ArtistRequest() == ArtistRequest()
    for value, field in (
        (run, "operations"),
        (run.limits, "budget_mills"),
        (run.attempts[SONG], "used"),
        (run.operation("pair"), "evidence"),
        (PAIR, "maximum_mills"),
        (GenerationQuote(REQUEST, Generation(SONG, 2), 90), "maximum_mills"),
        (PAIR.work, "choices"),
        (ArtistRequest(), "song"),
        (Listening(audio), "audio"),
        (RegionRepair(audio), "parent"),
    ):
        with pytest.raises(FrozenInstanceError):
            setattr(value, field, None)


def test_unidentified_work_cannot_bypass_song_or_take_limits() -> None:

    with pytest.raises(ValueError, match="song passage"):
        Generation(None, 1)
    for work in (Listening, RegionRepair):
        for revision in (
            AudioRevisionRef(" ", "1"),
            AudioRevisionRef("take", " "),
            None,
        ):
            with pytest.raises(ValueError, match="audio revision"):
                work(revision)


def test_a_run_can_pay_for_planning_then_generate_against_one_plan_revision() -> None:
    run = ProductionRun.create(LIMITS)
    run = run.reserve(Reservation("plan", 50, ArtistRequest()), SPACE)
    run = run.reserve(PAIR, SPACE)
    for other in (PassagePlanRevision("plan", "2"), PassagePlanRevision("other", "1")):
        song = SongPassage(other, SONG.scripture)
        with pytest.raises(ValueError, match="plan revision"):
            run.reserve(Reservation("other", 100, Generation(song, 1)), SPACE)


def test_a_half_cent_settlement_releases_the_exact_unused_amount() -> None:
    run = ProductionRun.create(
        RunLimits(budget_mills=95, attempts_per_song=4, repairs_per_take=0)
    )
    held = run.reserve(Reservation("pair", 90, Generation(SONG, 2)), SPACE)
    assert held.available_mills == 5
    settled = held.record("pair", Evidence(Status.SETTLED, charge_mills=45))
    assert (settled.spent_mills, settled.reserved_mills, settled.available_mills) == (
        45,
        0,
        50,
    )
    with pytest.raises(ValueError, match="budget"):
        settled.reserve(Reservation("next", 51, Generation(SONG, 2)), SPACE)


def test_a_generation_quote_requires_a_known_nonnegative_total() -> None:
    pair = Generation(SONG, 2)
    assert GenerationQuote(REQUEST, pair, 0).maximum_mills == 0
    with pytest.raises(ValueError, match="maximum"):
        GenerationQuote(REQUEST, pair, -1)


def test_an_inspected_quote_must_fit_both_remaining_allowances() -> None:
    run = ProductionRun.create(LIMITS).reserve(PAIR, SPACE)
    run.require_capacity(GenerationQuote(REQUEST, Generation(SONG, 2), 90))
    run.require_capacity(GenerationQuote(REQUEST, Generation(SONG, 4), 700))
    with pytest.raises(ValueError, match="budget"):
        run.require_capacity(GenerationQuote(REQUEST, Generation(SONG, 4), 701))
    with pytest.raises(ValueError, match="attempts"):
        run.require_capacity(GenerationQuote(REQUEST, Generation(SONG, 5), 700))


def test_a_generation_quote_needs_prepared_input_and_full_performance_choices() -> None:
    with pytest.raises(ValueError, match="generation request"):
        GenerationQuote(None, Generation(SONG, 2), 90)
    with pytest.raises(ValueError, match="generation request"):
        GenerationQuote(REQUEST, ArtistRequest(), 90)
