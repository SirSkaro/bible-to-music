from dataclasses import FrozenInstanceError, replace

import pytest

from bible_music.domain.arrangement import ArrangementRevision
from bible_music.domain.generation_progress import (
    GenerationProgress,
    GenerationReport,
    Recording,
)
from bible_music.domain.generation_request import GenerationRequest, GeneratorIdentity
from bible_music.domain.production_run import (
    Evidence,
    Generation,
    GenerationQuote,
    PaidOperation,
    PriceBasis,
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
    ArrangementRevision("music", "1"),
    GeneratorIdentity("local", "Studio"),
    "Sing together.",
    None,
    "Solo",
)
PAIR = GenerationProgress(
    "run",
    REQUEST,
    PaidOperation(Reservation("pair", RequestPrice(USD(300)), Generation(SONG, 2))),
)
SETTLED = Evidence(Status.SETTLED, "job", USD(175))
QUOTE = GenerationQuote(REQUEST, Generation(SONG, 2), RequestPrice(USD(300)))


def test_a_settled_pair_can_still_have_a_recording_to_retrieve() -> None:
    assert PAIR.needs_report
    settled = PAIR.advance(GenerationReport(SETTLED, ("first", "second", "first")))
    assert settled.operation.evidence == SETTLED
    assert settled.pending == ("first", "second")
    assert not settled.needs_report
    partial = replace(
        settled, recordings=(Recording("first", take_id="one"), Recording("second"))
    )
    assert partial.pending == ("second",)
    assert partial.outstanding
    assert partial.advance(GenerationReport(SETTLED, ("second", "first"))) == partial


@pytest.mark.parametrize("charge", [USD(0), USD(301)], ids=["zero", "above-maximum"])
def test_after_acceptance_results_and_a_same_job_receipt_can_arrive_in_either_order(
    charge: USD,
) -> None:
    accepted = PAIR.advance(GenerationReport(Evidence(Status.ACCEPTED, "job")))
    receipt = GenerationReport(Evidence(Status.SETTLED, "job", charge))
    results = GenerationReport(None, ("b", "a"))
    both = GenerationReport(receipt.evidence, results.result_ids)

    combined = accepted.advance(both)
    assert accepted.advance(receipt).advance(results) == combined
    assert accepted.advance(results).advance(receipt) == combined
    assert combined.advance(both) == combined


def test_the_first_final_report_fixes_retrieval_order_across_replays() -> None:
    accepted = PAIR.advance(GenerationReport(Evidence(Status.ACCEPTED)))
    forward = GenerationReport(None, ("a", "b"))
    reverse = GenerationReport(None, ("b", "a", "b"))

    assert accepted.advance(forward).advance(reverse).pending == ("a", "b")
    assert accepted.advance(reverse).advance(forward).pending == ("b", "a")


def test_the_first_of_two_conflicting_valid_amounts_is_the_debit() -> None:
    accepted = PAIR.advance(GenerationReport(Evidence(Status.ACCEPTED, "job")))
    free = GenerationReport(Evidence(Status.SETTLED, "job", USD(0)))
    paid = GenerationReport(SETTLED)

    first_free = accepted.advance(free).advance(paid).operation
    first_paid = accepted.advance(paid).advance(free).operation
    assert first_free.evidence.charge == first_paid.disputed_charge == USD(0)
    assert first_paid.evidence.charge == first_free.disputed_charge == USD(175)


def test_a_settlement_can_precede_the_final_result_list() -> None:
    settled = PAIR.advance(GenerationReport(SETTLED))
    assert settled.needs_report and settled.outstanding
    empty = settled.advance(GenerationReport(None, ()))
    assert empty.recordings == ()
    assert not empty.outstanding
    assert empty.operation.evidence == SETTLED
    with pytest.raises(ValueError, match="result"):
        empty.advance(GenerationReport(None, ("unexpected",)))


def test_a_refusal_needs_no_follow_up() -> None:
    refused = PAIR.advance(GenerationReport(Evidence(Status.REJECTED)))
    assert not refused.outstanding


@pytest.mark.parametrize(
    ("report", "reason"),
    [
        (GenerationReport(None, ("first",)), "accepted"),
        (GenerationReport(Evidence(Status.REJECTED), ("first",)), "accepted"),
        (GenerationReport(SETTLED, ("first", "second", "third")), "choices"),
        (GenerationReport(SETTLED, ("  ",)), "identity"),
    ],
)
def test_invalid_results_cannot_be_registered(
    report: GenerationReport, reason: str
) -> None:
    with pytest.raises(ValueError, match=reason):
        PAIR.advance(report)


def test_a_receipt_is_optional_after_saving_or_losing_every_original() -> None:
    accepted = PAIR.advance(
        GenerationReport(Evidence(Status.ACCEPTED, "job"), ("a", "b"))
    )
    finished = replace(
        accepted,
        recordings=(Recording("a", "take"), Recording("b", unavailable="Expired")),
    )
    assert finished.pending == ()
    assert not finished.outstanding and not finished.needs_report
    assert finished.operation.held == USD(0)
    assert finished.operation.calculated == USD(300)
    assert finished.operation.evidence.charge is None
    settled = finished.advance(
        GenerationReport(Evidence(Status.SETTLED, charge=USD(175)))
    )
    assert settled.operation.evidence == SETTLED
    assert settled.recordings == finished.recordings
    assert not settled.outstanding
    with pytest.raises(ValueError, match="Conflicting provider job"):
        finished.advance(GenerationReport(Evidence(Status.SETTLED, "other", USD(175))))


def test_a_different_kind_of_billable_work_cannot_describe_generation() -> None:
    from bible_music.domain.production_run import ArtistRequest

    with pytest.raises(ValueError, match="generation"):
        replace(
            PAIR,
            operation=PaidOperation(
                Reservation("artist", RequestPrice(USD(0)), ArtistRequest())
            ),
        )


def test_a_saved_recording_cannot_also_be_unavailable() -> None:
    with pytest.raises(ValueError, match="saved"):
        Recording("x", "original", "expired")


@pytest.mark.parametrize(
    ("value", "field"),
    [
        (PAIR, "operation"),
        (GenerationReport(SETTLED), "evidence"),
        (Recording("first"), "take_id"),
    ],
)
def test_saved_progress_is_an_immutable_snapshot(value: object, field: str) -> None:
    with pytest.raises(FrozenInstanceError):
        setattr(value, field, getattr(value, field))


def test_a_later_status_check_cannot_drop_or_replace_a_known_result() -> None:
    pair = PAIR.advance(GenerationReport(SETTLED, ("a", "b")))
    for changed in (("a",), ("a", "different")):
        with pytest.raises(ValueError, match="result"):
            pair.advance(GenerationReport(None, changed))


def test_a_local_refusal_ends_only_the_matching_unsubmitted_request() -> None:
    with pytest.raises(ValueError, match="quote"):
        PAIR.reject_unsubmitted(replace(QUOTE, work=Generation(SONG, 1)))
    refused = PAIR.reject_unsubmitted(QUOTE)
    assert refused.operation.evidence == Evidence(Status.REJECTED)
    assert not refused.outstanding


def test_a_local_refusal_cannot_release_another_callers_submission() -> None:
    sending = PAIR.begin_submission(QUOTE)
    with pytest.raises(ValueError, match="fresh reservation"):
        sending.reject_unsubmitted(QUOTE)


def test_confirmed_rejection_can_resolve_an_uncertain_submission() -> None:
    sending = PAIR.begin_submission(QUOTE)
    confirmed = sending.advance(GenerationReport(Evidence(Status.REJECTED)))
    assert confirmed.operation.held == USD(0)
    assert not confirmed.outstanding


def test_a_reloaded_request_can_begin_submission_on_the_same_terms() -> None:
    reloaded = replace(PAIR, request=replace(REQUEST))
    sending = reloaded.begin_submission(QUOTE)
    assert sending.operation.evidence == Evidence(Status.UNCERTAIN)
    assert sending.operation.held == USD(300)
    assert sending.needs_report
    assert sending.advance(GenerationReport(SETTLED)) == PAIR.advance(
        GenerationReport(SETTLED)
    )


@pytest.mark.parametrize(
    "changed",
    [
        replace(QUOTE, price=RequestPrice(USD(299))),
        replace(QUOTE, price=RequestPrice(USD(300), PriceBasis.ESTIMATE)),
        replace(QUOTE, work=Generation(SONG, 1)),
        replace(QUOTE, request=replace(REQUEST, lyrics="Other words")),
    ],
)
def test_a_changed_quote_cannot_begin_submission(changed: GenerationQuote) -> None:
    with pytest.raises(ValueError, match="quote"):
        PAIR.begin_submission(changed)


@pytest.mark.parametrize(
    "evidence",
    [
        Evidence(Status.UNCERTAIN),
        Evidence(Status.REJECTED),
        Evidence(Status.ACCEPTED),
        SETTLED,
    ],
)
def test_only_a_fresh_reservation_can_begin_submission(evidence: Evidence) -> None:
    progress = PAIR.advance(GenerationReport(evidence))
    with pytest.raises(ValueError, match="fresh reservation"):
        progress.begin_submission(QUOTE)


@pytest.mark.parametrize("final", [(), ("only",)])
def test_an_accepted_pair_costs_the_full_price_even_when_fewer_recordings_arrive(
    final: tuple[str, ...],
) -> None:
    job = PAIR.advance(GenerationReport(Evidence(Status.ACCEPTED, "job")))
    assert job.needs_report and job.outstanding
    results = job.advance(GenerationReport(None, final))
    assert results.operation.calculated == USD(300)
    assert results.operation.held == USD(0)
    assert results.pending == final and results.outstanding == bool(final)
    assert not results.needs_report


@pytest.mark.parametrize(
    "previous, disputed",
    [
        (Evidence(Status.ACCEPTED, "job"), USD(301)),
        (SETTLED, USD(0)),
        (Evidence(Status.SETTLED, "job", USD(0)), USD(175)),
    ],
    ids=["above-maximum", "lower-than-debit", "above-zero-debit"],
)
def test_the_same_job_can_deliver_despite_a_conflicting_receipt(
    previous: Evidence, disputed: USD
) -> None:
    known = PAIR.advance(GenerationReport(previous))
    # The provider and the saved operation supply independently decoded IDs.
    reported_job = b"job".decode()
    report = GenerationReport(
        Evidence(Status.SETTLED, reported_job, disputed), ("one", "two")
    )
    results = known.advance(report)
    assert results.pending == ("one", "two")
    assert results.operation.evidence == previous
    assert results.operation.disputed_charge == disputed
    assert results.advance(report) == results
    another = Evidence(Status.SETTLED, "job", USD(400))
    assert results.advance(GenerationReport(another)) == results
    with pytest.raises(ValueError, match="result"):
        results.advance(GenerationReport(another, ("one",)))


@pytest.mark.parametrize(
    "known, reported, reason",
    [
        (None, None, "charge"),
        (None, "job", "charge"),
        ("job", None, "charge"),
        ("job", "other", "job"),
    ],
)
def test_a_disputed_receipt_needs_independent_proof_of_the_same_job(
    known: str | None, reported: str | None, reason: str
) -> None:
    accepted = PAIR.advance(GenerationReport(Evidence(Status.ACCEPTED, known)))
    report = GenerationReport(Evidence(Status.SETTLED, reported, USD(301)), ("a",))
    with pytest.raises(ValueError, match=reason):
        accepted.advance(report)


def test_a_dispute_cannot_prevent_a_later_valid_settlement() -> None:
    accepted = PAIR.advance(GenerationReport(Evidence(Status.ACCEPTED, "job")))
    disputed = accepted.advance(
        GenerationReport(Evidence(Status.SETTLED, "job", USD(301)))
    )
    assert disputed.needs_report
    assert disputed.operation.disputed_charge == USD(301)
    finished = disputed.advance(GenerationReport(SETTLED, ()))
    assert finished.operation.evidence == SETTLED
    assert finished.operation.disputed_charge == USD(301)
    assert not finished.outstanding


@pytest.mark.parametrize(
    "evidence, amount",
    [
        (Evidence(Status.ACCEPTED), USD(301)),
        (Evidence(Status.ACCEPTED, "job"), USD(300)),
        (SETTLED, USD(175)),
    ],
)
def test_a_saved_dispute_requires_an_identified_job_and_an_actual_conflict(
    evidence: Evidence, amount: USD
) -> None:
    with pytest.raises(ValueError, match="disputed"):
        PaidOperation(PAIR.operation.reservation, evidence, disputed_charge=amount)


@pytest.mark.parametrize(
    "recordings",
    [
        (Recording("a"), Recording("a", "one")),
        (Recording("a", "same"), Recording("b", "same")),
    ],
    ids=["duplicate-result", "duplicate-take"],
)
def test_reconstituted_recordings_identify_distinct_results_and_takes(
    recordings: tuple[Recording, ...],
) -> None:
    settled = PAIR.advance(GenerationReport(SETTLED))
    with pytest.raises(ValueError, match="distinct"):
        replace(settled, recordings=recordings)


@pytest.mark.parametrize("blank", ["", " \t\n"])
def test_an_empty_take_or_loss_reason_cannot_finish_a_recording(blank: str) -> None:
    with pytest.raises(ValueError, match="reason"):
        Recording("a", unavailable=blank)
    with pytest.raises(ValueError, match="take"):
        Recording("a", take_id=blank)


def test_a_debit_above_an_estimate_is_spending_evidence_even_with_results() -> None:
    estimated = replace(
        PAIR.operation.reservation, price=RequestPrice(USD(300), PriceBasis.ESTIMATE)
    )
    job = PaidOperation(estimated, Evidence(Status.ACCEPTED, "job"))
    report = GenerationReport(Evidence(Status.SETTLED, "job", USD(301)), ("a", "b"))
    delivered = replace(PAIR, operation=job).advance(report)
    assert delivered.operation.evidence.charge == USD(301)
    assert delivered.operation.disputed_charge is None
    assert delivered.pending == ("a", "b")


def test_delivery_can_end_without_a_result_list_before_or_after_settlement() -> None:
    accepted = PAIR.advance(GenerationReport(Evidence(Status.ACCEPTED, "job")))
    lost = GenerationReport(None, delivery_loss="Originals deleted.")
    closed = accepted.advance(lost)
    assert closed.delivery_loss == "Originals deleted."
    assert closed.recordings is None
    assert not closed.needs_report
    assert not closed.outstanding
    assert closed.operation == accepted.operation
    assert closed.advance(lost) == closed
    receipt = GenerationReport(SETTLED)
    assert closed.advance(receipt) == accepted.advance(receipt).advance(lost)
    assert closed.advance(receipt).operation.evidence == SETTLED


@pytest.mark.parametrize("reason", ["", "  "])
def test_closing_unknown_delivery_needs_a_reason_and_accepted_work(reason: str) -> None:
    accepted = PAIR.advance(GenerationReport(SETTLED))
    with pytest.raises(ValueError, match="reason"):
        replace(accepted, delivery_loss=reason)
    with pytest.raises(ValueError, match="accepted"):
        PAIR.advance(GenerationReport(None, delivery_loss="Deleted."))


def test_a_loss_without_identified_results_cannot_claim_an_empty_set_or_reopen() -> (
    None
):
    with pytest.raises(ValueError, match="results"):
        GenerationReport(None, (), delivery_loss="Deleted.")
    closed = PAIR.advance(GenerationReport(SETTLED, delivery_loss="Deleted."))
    for results in ((), ("a",)):
        with pytest.raises(ValueError, match="results"):
            closed.advance(GenerationReport(None, results))


def test_late_loss_preserves_saved_takes_previous_losses_and_retrieval_order() -> None:
    accepted = PAIR.advance(
        GenerationReport(Evidence(Status.ACCEPTED, "job"), ("b", "a"))
    )
    saved = Recording("b", take_id="take")
    partial = replace(accepted, recordings=(saved, Recording("a")))
    loss = GenerationReport(None, delivery_loss="Deleted.")
    closed = partial.advance(loss)
    assert closed.recordings == (saved, Recording("a", unavailable="Deleted."))
    assert closed.delivery_loss is None
    assert not closed.outstanding
    assert closed.advance(GenerationReport(None, ("a", "b"))) == closed
    assert closed.advance(GenerationReport(None, delivery_loss="Removed.")) == closed
    receipt = GenerationReport(SETTLED)
    assert closed.advance(receipt) == partial.advance(receipt).advance(loss)
