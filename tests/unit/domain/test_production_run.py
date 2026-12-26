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
    PriceBasis,
    ProductionRun,
    RegionRepair,
    RequestPrice,
    Reservation,
    RunLimits,
    Status,
    Usage,
)
from bible_music.domain.recording_storage import (
    RecordingLimit,
    WorkspaceRecordingStorage,
)
from bible_music.domain.run_balance import RunBalance
from bible_music.domain.scripture import (
    PassagePlanRevision,
    ScriptureRange,
    SongPassage,
)
from bible_music.domain.take import AudioRevisionRef
from bible_music.domain.usd import USD

pytestmark = [pytest.mark.unit, pytest.mark.q2]

SONG = SongPassage(PassagePlanRevision("plan", "1"), ScriptureRange("edition", 0, 6))
SPACE = WorkspaceRecordingStorage(RecordingLimit(None), 0, ())
LIMITS = RunLimits(USD(1_000), 6, 1)
REQUEST = GenerationRequest(
    ArrangementRevision("first", "1"),
    GeneratorIdentity("local", "voice"),
    "Sing",
    None,
    "Solo",
)
PAIR = Reservation("pair", RequestPrice(USD(300)), Generation(SONG, 2))


def test_hold_the_entire_quote_and_one_slot_per_choice() -> None:
    run = ProductionRun.create(LIMITS)
    held = run.reserve(PAIR, SPACE)
    assert held.run_id == run.run_id
    assert held.balance == RunBalance(
        cap=USD(1_000), reserved=USD(300), calculated=USD(0), settled=USD(0)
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
        run.reserve(
            Reservation("more", RequestPrice(USD(maximum)), Generation(SONG, choices)),
            SPACE,
        )
    assert run.balance.available == USD(700)
    assert run.attempts[SONG].remaining == 4
    exact = run.reserve(
        Reservation("last", RequestPrice(USD(700)), Generation(SONG, 4)), SPACE
    )
    assert exact.balance.available == USD(0)
    assert exact.attempts[SONG].remaining == 0


@pytest.mark.parametrize("value", [-1, True, 1.5, None])
def test_only_whole_nonnegative_amounts_and_counts_can_enter_the_ledger(
    value: int,
) -> None:
    with pytest.raises(ValueError, match="whole"):
        USD(value)
    with pytest.raises(ValueError, match="budget"):
        RunLimits(value, 6, 1)
    for limits in ((USD(1000), value, 1), (USD(1000), 6, value)):
        with pytest.raises(ValueError, match="whole"):
            RunLimits(*limits)
    with pytest.raises(ValueError, match="price"):
        Reservation("pair", RequestPrice(value), Generation(SONG, 2))
    with pytest.raises(ValueError, match="choices"):
        Generation(SONG, value)


def test_free_generation_still_needs_at_least_one_attempt() -> None:
    with pytest.raises(ValueError, match="choices"):
        Generation(SONG, 0)
    run = ProductionRun.create(RunLimits(USD(0), 1, 0))
    assert run.reserve(
        Reservation("free", RequestPrice(USD(0)), Generation(SONG, 1)), SPACE
    ).balance.available == USD(0)


def test_the_same_identity_never_grants_a_second_submission() -> None:
    run = ProductionRun.create(LIMITS).reserve(PAIR, SPACE)
    assert run.run_id and run.run_id != ProductionRun.create(LIMITS).run_id
    for request in (
        PAIR,
        Reservation("pair", RequestPrice(USD(1)), Generation(SONG, 1)),
    ):
        with pytest.raises(ValueError, match="already"):
            run.reserve(request, SPACE)
    with pytest.raises(ValueError, match="operation identity"):
        Reservation(" ", RequestPrice(USD(1)), Generation(SONG, 1))


def test_new_performances_need_at_least_one_byte_of_room() -> None:
    run = ProductionRun.create(LIMITS)
    for used in (10, 11):
        with pytest.raises(ValueError, match="recording limit"):
            run.reserve(PAIR, WorkspaceRecordingStorage(RecordingLimit(10), used, ()))
    held = run.reserve(PAIR, WorkspaceRecordingStorage(RecordingLimit(10), 9, ()))
    assert held.balance.reserved == USD(300)


def test_five_accepted_performances_leave_no_room_for_a_pair_even_after_a_discount() -> (
    None
):
    five = Reservation("five", RequestPrice(USD(700)), Generation(SONG, 5))
    held = ProductionRun.create(LIMITS).reserve(five, SPACE)
    accepted = held.record("five", Evidence(Status.ACCEPTED, "job-41"))
    assert accepted.balance.spent == USD(700) and accepted.remaining_attempts(SONG) == 1
    settled = accepted.record("five", Evidence(Status.SETTLED, charge=USD(450)))
    with pytest.raises(ValueError, match="attempts"):
        settled.reserve(PAIR, SPACE)
    assert settled.balance.available == USD(550)
    assert settled.attempts[SONG] == Usage(6, 5, 0)


def test_acceptance_moves_the_hold_to_spending_and_settlement_replaces_it() -> None:
    held = ProductionRun.create(LIMITS).reserve(PAIR, SPACE)
    accepted = held.record("pair", Evidence(Status.ACCEPTED, job_id="job-9"))
    assert accepted.attempts == {SONG: Usage(6, 2, 0)}
    assert accepted.balance == RunBalance(
        cap=USD(1_000), reserved=USD(0), calculated=USD(300), settled=USD(0)
    )
    assert accepted.record("pair", Evidence(Status.ACCEPTED)) == accepted
    settled = accepted.record("pair", Evidence(Status.SETTLED, charge=USD(175)))
    assert settled.attempts == {SONG: Usage(6, 2, 0)}
    assert settled.balance == RunBalance(
        cap=USD(1_000), reserved=USD(0), calculated=USD(0), settled=USD(175)
    )
    assert settled.operation("pair").evidence == Evidence(
        Status.SETTLED, "job-9", USD(175)
    )
    assert settled.record("pair", Evidence(Status.SETTLED, charge=USD(175))) == settled


@pytest.mark.parametrize("charge", [None, -1, True, 0.5, USD(301)])
def test_contradictory_charges_leave_the_full_reservation_intact(
    charge: USD | int | None,
) -> None:
    held = ProductionRun.create(LIMITS).reserve(PAIR, SPACE)
    with pytest.raises(ValueError, match="charge"):
        held.record("pair", Evidence(Status.SETTLED, charge=charge))
    assert held.balance.reserved == USD(300)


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
    settled = accepted.record("pair", Evidence(Status.SETTLED, charge=USD(300)))
    assert settled.balance.spent == USD(300)
    with pytest.raises(ValueError, match="final"):
        settled.record("pair", Evidence(Status.SETTLED, charge=USD(299)))
    assert settled.record("pair", Evidence(Status.ACCEPTED)) == settled


@pytest.mark.parametrize("charge", [USD(0), USD(175)])
def test_job_identity_and_settlement_can_arrive_in_either_order(charge: USD) -> None:
    held = ProductionRun.create(LIMITS).reserve(PAIR, SPACE)
    receipt = Evidence(Status.SETTLED, charge=charge)
    accepted = Evidence(Status.ACCEPTED, "job")
    together = Evidence(Status.SETTLED, "job", charge)
    settled = held.record("pair", receipt)
    expected = held.record("pair", together)
    assert settled.record("pair", together) == expected
    assert settled.record("pair", accepted) == expected
    assert held.record("pair", accepted).record("pair", receipt) == expected
    assert expected.record("pair", accepted) == expected


@pytest.mark.parametrize("status", [Status.RESERVED, Status.ACCEPTED])
def test_only_settlement_can_carry_a_charge(status: Status) -> None:
    with pytest.raises(ValueError, match="charge"):
        Evidence(status, charge=USD(0))


def test_uncertain_work_retains_both_holds_until_confirmed_rejected() -> None:
    run = ProductionRun.create(LIMITS).reserve(PAIR, SPACE)
    pending = run.record("pair", Evidence(Status.UNCERTAIN))
    assert pending.balance.available == USD(700)
    assert pending.attempts == {SONG: Usage(6, 0, 2)}
    released = pending.record("pair", Evidence(Status.REJECTED))
    assert released.balance.available == USD(1_000)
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
    settled = confirmed.record("pair", Evidence(Status.SETTLED, charge=USD(0)))
    assert settled.balance.available == USD(1_000)
    assert settled.attempts == {SONG: Usage(6, 2, 0)}


@pytest.mark.parametrize("status", [Status.UNCERTAIN, Status.RESERVED, Status.REJECTED])
def test_a_provider_job_is_evidence_of_acceptance(status: Status) -> None:
    with pytest.raises(ValueError, match="job"):
        Evidence(status, "job-42")


def test_at_capacity_artist_and_listener_use_only_budget_and_a_repair_uses_its_own_allowance() -> (
    None
):

    full = WorkspaceRecordingStorage(RecordingLimit(0), 5, ())
    run = ProductionRun.create(RunLimits(USD(500), 0, 1))
    audio = AudioRevisionRef("take", "original")
    run = run.reserve(
        Reservation("proposal", RequestPrice(USD(150)), ArtistRequest()), full
    )
    run = run.reserve(
        Reservation("listen", RequestPrice(USD(50)), Listening(audio)), full
    )
    run = run.reserve(
        Reservation("edit", RequestPrice(USD(200)), RegionRepair(audio)), full
    )
    assert run.attempts == {}
    assert run.repairs == {"take": Usage(1, 0, 1)}
    assert run.balance.available == USD(100)
    with pytest.raises(ValueError, match="budget"):
        run.reserve(
            Reservation("listen-again", RequestPrice(USD(101)), Listening(audio)), full
        )
    with pytest.raises(ValueError, match="repair"):
        run.reserve(
            Reservation(
                "again",
                RequestPrice(USD(100)),
                RegionRepair(AudioRevisionRef("take", "child")),
            ),
            full,
        )
    run = run.record("edit", Evidence(Status.ACCEPTED))
    assert run.repairs == {"take": Usage(1, 1, 0)}
    other = RegionRepair(AudioRevisionRef("other", "original"))
    run = run.reserve(Reservation("other", RequestPrice(USD(100)), other), full)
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
    run = ProductionRun.create(RunLimits(USD(900), 2, 1))
    for i, song in enumerate(songs):
        run = run.reserve(
            Reservation(str(i), RequestPrice(USD(300)), Generation(song, 2)), SPACE
        )
    run = run.record("1", Evidence(Status.SETTLED, charge=USD(150)))
    assert [op.reservation.operation_id for op in run.operations] == ["0", "1", "2"]
    assert run.attempts == {
        SONG: Usage(2, 0, 2),
        songs[1]: Usage(2, 2, 0),
        songs[2]: Usage(2, 0, 2),
    }
    assert run.balance.available == USD(150)
    with pytest.raises(ValueError, match="attempt"):
        run.reserve(
            Reservation("extra", RequestPrice(USD(1)), Generation(songs[1], 1)), SPACE
        )


def test_invalid_run_or_operation_cannot_bypass_admission_on_restore() -> None:
    run = ProductionRun.create(LIMITS).reserve(PAIR, SPACE)
    with pytest.raises(ValueError, match="run identity"):
        ProductionRun.reconstitute(" ", LIMITS, ())
    with pytest.raises(ValueError, match="budget"):
        ProductionRun.reconstitute(
            "restored", RunLimits(USD(299), 6, 1), run.operations
        )
    with pytest.raises(ValueError, match="work"):
        Reservation("unknown", RequestPrice(USD(100)), None)
    with pytest.raises(ValueError, match="evidence"):
        run.record("pair", Evidence(Status.RESERVED))


def test_interleaved_work_contributes_once_per_operation_and_once_per_choice() -> None:
    run = ProductionRun.create(LIMITS).reserve(PAIR, SPACE)
    run = run.record("pair", Evidence(Status.ACCEPTED))
    run = run.reserve(
        Reservation("rearrange", RequestPrice(USD(50)), ArtistRequest()), SPACE
    )
    run = run.reserve(
        Reservation("second pair", RequestPrice(USD(300)), Generation(SONG, 2)), SPACE
    )
    run = run.record("second pair", Evidence(Status.SETTLED, charge=USD(230)))
    run = run.reserve(
        Reservation(
            "listen", RequestPrice(USD(25)), Listening(AudioRevisionRef("take", "1"))
        ),
        SPACE,
    ).record("listen", Evidence(Status.UNCERTAIN))
    assert run.attempts[SONG] == Usage(6, 4, 0)
    assert run.balance == RunBalance(
        cap=USD(1_000), reserved=USD(75), calculated=USD(300), settled=USD(230)
    )


def test_ledger_values_cannot_be_changed_after_admission() -> None:

    audio = AudioRevisionRef("take", "1")
    run = ProductionRun.create(LIMITS).reserve(PAIR, SPACE)
    assert ArtistRequest() == ArtistRequest()
    for value, field in (
        (run, "operations"),
        (run.limits, "budget"),
        (run.balance, "reserved"),
        (run.attempts[SONG], "used"),
        (run.operation("pair"), "evidence"),
        (PAIR, "price"),
        (PAIR.price, "amount"),
        (PAIR.price.amount, "billionths"),
        (PAIR.price, "basis"),
        (GenerationQuote(REQUEST, Generation(SONG, 2), RequestPrice(USD(90))), "price"),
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
    run = run.reserve(
        Reservation("plan", RequestPrice(USD(50)), ArtistRequest()), SPACE
    )
    run = run.reserve(PAIR, SPACE)
    for other in (PassagePlanRevision("plan", "2"), PassagePlanRevision("other", "1")):
        song = SongPassage(other, SONG.scripture)
        with pytest.raises(ValueError, match="plan revision"):
            run.reserve(
                Reservation("other", RequestPrice(USD(100)), Generation(song, 1)), SPACE
            )


def test_a_half_cent_settlement_releases_the_exact_unused_amount() -> None:
    run = ProductionRun.create(
        RunLimits(budget=USD(95_000_000), attempts_per_song=4, repairs_per_take=0)
    )
    held = run.reserve(
        Reservation("pair", RequestPrice(USD(90_000_000)), Generation(SONG, 2)), SPACE
    )
    assert held.balance.available == USD(5_000_000)
    settled = held.record("pair", Evidence(Status.SETTLED, charge=USD(45_000_000)))
    assert settled.balance.available == USD(50_000_000)
    with pytest.raises(ValueError, match="budget"):
        settled.reserve(
            Reservation("next", RequestPrice(USD(51_000_000)), Generation(SONG, 2)),
            SPACE,
        )


def test_a_generation_quote_requires_a_known_nonnegative_total() -> None:
    pair = Generation(SONG, 2)
    assert GenerationQuote(REQUEST, pair, RequestPrice(USD(0))).price.amount == USD(0)
    with pytest.raises(ValueError, match="price"):
        GenerationQuote(REQUEST, pair, RequestPrice(None))


def test_initial_limits_can_assess_an_exact_quote_before_a_run_exists() -> None:
    quote = GenerationQuote(REQUEST, Generation(SONG, 2), RequestPrice(USD(90)))
    RunLimits(USD(90), 2, 0).require_capacity(quote)
    with pytest.raises(ValueError, match="budget"):
        RunLimits(USD(89), 2, 0).require_capacity(quote)
    with pytest.raises(ValueError, match="attempts"):
        RunLimits(USD(90), 1, 0).require_capacity(quote)


def test_an_inspected_quote_must_fit_both_remaining_allowances() -> None:
    run = ProductionRun.create(LIMITS).reserve(PAIR, SPACE)
    run.require_capacity(
        GenerationQuote(REQUEST, Generation(SONG, 2), RequestPrice(USD(90)))
    )
    run.require_capacity(
        GenerationQuote(REQUEST, Generation(SONG, 4), RequestPrice(USD(700)))
    )
    with pytest.raises(ValueError, match="budget"):
        run.require_capacity(
            GenerationQuote(REQUEST, Generation(SONG, 4), RequestPrice(USD(701)))
        )
    with pytest.raises(ValueError, match="attempts"):
        run.require_capacity(
            GenerationQuote(REQUEST, Generation(SONG, 5), RequestPrice(USD(700)))
        )


def test_a_generation_quote_needs_prepared_input_and_full_performance_choices() -> None:
    with pytest.raises(ValueError, match="generation request"):
        GenerationQuote(None, Generation(SONG, 2), RequestPrice(USD(90)))
    with pytest.raises(ValueError, match="generation request"):
        GenerationQuote(REQUEST, ArtistRequest(), RequestPrice(USD(90)))


def test_a_confirmed_debit_can_exceed_an_estimate_without_increasing_authority() -> (
    None
):

    run = ProductionRun.create(RunLimits(USD(50), 2, 0))
    song = Generation(SONG, 1)
    price = RequestPrice(USD(45), PriceBasis.ESTIMATE)
    held = run.reserve(Reservation("solo", price, song), SPACE)
    assert held.balance.available == USD(5)
    accepted = held.record("solo", Evidence(Status.ACCEPTED))
    debit = Evidence(Status.SETTLED, charge=USD(52))
    settled = accepted.record("solo", debit)
    assert settled.operation("solo").reservation.price == price
    assert settled.balance.overrun == USD(2)
    assert settled.record("solo", debit) == settled
    with pytest.raises(ValueError, match="budget"):
        settled.reserve(Reservation("next", RequestPrice(USD(1)), song), SPACE)


def test_only_a_known_price_with_an_explicit_basis_can_be_admitted() -> None:
    with pytest.raises(ValueError, match="estimate"):
        RequestPrice(USD(45), "estimate")
    with pytest.raises(ValueError, match="price"):
        GenerationQuote(REQUEST, PAIR.work, None)
    with pytest.raises(ValueError, match="price"):
        Reservation("pair", None, PAIR.work)


def test_a_debit_above_an_estimate_reduces_room_for_the_next_request() -> None:
    run = ProductionRun.create(RunLimits(USD(100), 3, 0))
    work = Generation(SONG, 1)
    held = run.reserve(
        Reservation("one", RequestPrice(USD(45), PriceBasis.ESTIMATE), work), SPACE
    )
    settled = held.record("one", Evidence(Status.SETTLED, charge=USD(55)))
    assert settled.balance.available == USD(45)
    with pytest.raises(ValueError, match="budget"):
        settled.reserve(Reservation("next", RequestPrice(USD(46)), work), SPACE)
    final = settled.reserve(Reservation("last", RequestPrice(USD(45)), work), SPACE)
    assert final.balance.available == USD(0)
    with pytest.raises(ValueError, match="budget"):
        ProductionRun.reconstitute(
            "restored", RunLimits(USD(89), 3, 0), final.operations
        )


def test_a_larger_debit_cannot_erase_another_outstanding_hold() -> None:
    run = ProductionRun.create(RunLimits(USD(90), 2, 0))
    work = Generation(SONG, 1)
    estimate = RequestPrice(USD(45), PriceBasis.ESTIMATE)
    for operation in ("first", "second"):
        run = run.reserve(Reservation(operation, estimate, work), SPACE)
    run = run.record("second", Evidence(Status.UNCERTAIN))
    run = run.record("first", Evidence(Status.SETTLED, charge=USD(60)))
    balance = run.balance
    assert balance.reserved == USD(45) and balance.overrun == USD(15)
    released = run.record("second", Evidence(Status.REJECTED))
    assert released.balance.available == USD(30)
    assert released.operation("second").authorized == USD(0)


def test_settling_one_billionth_below_the_estimate_returns_it_once() -> None:
    run = ProductionRun.create(RunLimits(USD(1_000_000_000), 1, 0))
    estimate = RequestPrice(USD(48_000_001), PriceBasis.ESTIMATE)
    held = run.reserve(Reservation("solo", estimate, Generation(SONG, 1)), SPACE)
    assert held.balance.available == USD(951_999_999)
    accepted = held.record("solo", Evidence(Status.ACCEPTED, "job"))
    assert accepted.balance.calculated == USD(48_000_001)
    receipt = Evidence(Status.SETTLED, charge=USD(48_000_000))
    settled = accepted.record("solo", receipt)
    assert settled.balance.available == USD(952_000_000)
    assert settled.operation("solo").reservation.price == estimate
    assert settled.record("solo", receipt) == settled
