"""Commissioning counts accepted choices even before a recording arrives."""

from dataclasses import FrozenInstanceError, replace

import pytest

from bible_music.domain.arrangement import ArrangementRevision
from bible_music.domain.generation_request import GenerationRequest, GeneratorIdentity
from bible_music.domain.production_objective import (
    BatchAuthority,
    BatchIntervention,
    ProductionObjective,
)
from bible_music.domain.production_run import (
    Evidence,
    Generation,
    GenerationQuote,
    PaidOperation,
    PriceBasis,
    RequestPrice,
    Reservation,
    Status,
    Usage,
)
from bible_music.domain.scripture import (
    PassagePlanRevision,
    ScriptureRange,
    SongPassage,
)
from bible_music.domain.usd import USD

pytestmark = [pytest.mark.unit, pytest.mark.q2]
SONG = SongPassage(PassagePlanRevision("plan", "1"), ScriptureRange("edition", 0, 3))
APPROVAL = ArrangementRevision("arrangement", "2")
GENERATOR = GeneratorIdentity("studio", "song", "reasoning")
REQUEST = GenerationRequest(APPROVAL, GENERATOR, "Remember these words", None, "Choir")
PAIR = GenerationQuote(
    REQUEST, Generation(SONG, 2), RequestPrice(USD(90_000_000), PriceBasis.ESTIMATE)
)


def objective() -> ProductionObjective:
    return ProductionObjective.create(
        replace(SONG), replace(APPROVAL), replace(GENERATOR), 5, True
    )


def test_delegation_allows_a_discount_without_lowering_the_ceiling() -> None:
    saved = BatchAuthority(objective())
    with pytest.raises(ValueError, match="Delegate"):
        saved.require_request(PAIR)
    delegated = saved.delegate(PAIR)
    delegated.require_request(replace(PAIR, price=replace(PAIR.price, amount=USD(0))))
    delegated.require_request(PAIR)
    with pytest.raises(ValueError, match="ceiling"):
        delegated.require_request(
            replace(PAIR, price=replace(PAIR.price, amount=USD(90_000_001)))
        )


def test_only_the_saved_song_approval_and_generator_can_be_delegated() -> None:
    for altered in (
        replace(
            objective(), song=replace(SONG, scripture=ScriptureRange("edition", 0, 4))
        ),
        replace(objective(), approval=replace(APPROVAL, revision="3")),
        replace(objective(), generator=replace(GENERATOR, model="v2")),
    ):
        with pytest.raises(ValueError, match="saved"):
            BatchAuthority(altered).delegate(PAIR)


@pytest.mark.parametrize(
    "changed",
    [
        replace(PAIR, work=Generation(SONG, 1)),
        replace(PAIR, request=replace(REQUEST, settings="Solo")),
        replace(PAIR, price=RequestPrice(USD(1), PriceBasis.MAXIMUM)),
    ],
)
def test_a_discount_cannot_change_other_terms(changed: GenerationQuote) -> None:
    delegated = BatchAuthority(objective()).delegate(PAIR)
    with pytest.raises(ValueError, match="changed"):
        delegated.require_request(changed)
    with pytest.raises(ValueError, match="already"):
        delegated.delegate(changed)


def pair(identity: str, status: Status) -> PaidOperation:
    return PaidOperation(
        Reservation(identity, PAIR.price, replace(PAIR.work)),
        Evidence(status, charge=USD(100_000_000) if status is Status.SETTLED else None),
    )


@pytest.mark.parametrize(
    ("status", "used", "held"),
    [
        (Status.RESERVED, 2, 2),
        (Status.UNCERTAIN, 2, 2),
        (Status.ACCEPTED, 4, 0),
        (Status.SETTLED, 4, 0),
        (Status.REJECTED, 2, 0),
    ],
)
def test_a_pair_fits_again_only_on_proven_rejection(
    status: Status, used: int, held: int
) -> None:
    batch = BatchAuthority(
        objective(), PAIR, (pair("a", Status.ACCEPTED), pair("b", status))
    )
    assert batch.usage == Usage(5, used, held)
    if status is Status.REJECTED:
        batch.require_request(PAIR)
    else:
        with pytest.raises(ValueError, match=r"requires 2.*1 remaining"):
            batch.require_request(PAIR)


def test_full_and_held_are_different_stopping_reasons() -> None:
    two = replace(objective(), performances=2)
    for outcome, reason in [
        (Status.ACCEPTED, "Batch complete"),
        (Status.RESERVED, "awaiting acceptance"),
    ]:
        with pytest.raises(ValueError, match=reason):
            BatchAuthority(two, PAIR, (pair("first", outcome),)).require_request(PAIR)


def test_reopening_does_not_accept_excess_or_unrelated_commissions() -> None:
    commissioned = pair("first", Status.ACCEPTED)
    with pytest.raises(ValueError, match="target"):
        BatchAuthority(replace(objective(), performances=1), PAIR, (commissioned,))
    with pytest.raises(ValueError, match="match"):
        BatchAuthority(objective(), None, (commissioned,))
    with pytest.raises(ValueError, match="match"):
        BatchAuthority(
            objective(), replace(PAIR, work=Generation(SONG, 1)), (commissioned,)
        )


def test_an_exact_fit_can_be_commissioned_with_reconstructed_values() -> None:
    batch = BatchAuthority(replace(objective(), performances=2)).delegate(PAIR)
    batch.require_request(
        replace(PAIR, request=replace(REQUEST), work=replace(PAIR.work))
    )
    with pytest.raises(FrozenInstanceError):
        batch.terms = None


def test_a_maximum_cannot_be_replaced_by_an_estimate_either() -> None:
    maximum = replace(PAIR, price=RequestPrice(USD(90_000_000)))
    with pytest.raises(ValueError, match="basis changed"):
        BatchAuthority(objective(), maximum).require_request(PAIR)


def test_pausing_and_resuming_preserve_every_term_and_operation() -> None:
    issued = BatchAuthority(objective(), PAIR, (pair("a", Status.ACCEPTED),))
    assert issued.interventions == (BatchIntervention.PAUSE, BatchIntervention.STOP)
    paused = issued.intervene(BatchIntervention.PAUSE)
    assert paused.interventions == (BatchIntervention.RESUME, BatchIntervention.STOP)
    with pytest.raises(ValueError, match="Batch paused"):
        paused.require_request(PAIR)
    active = paused.intervene(BatchIntervention.RESUME)
    assert active.terms == PAIR and active.operations == issued.operations
    assert not active.closed and not paused.closed
    assert active.usage == Usage(5, 2, 0)
    active.require_request(PAIR)
    for batch in (BatchAuthority(objective()), issued, paused):
        for action in set(BatchIntervention) - set(batch.interventions):
            with pytest.raises(ValueError, match="unavailable"):
                batch.intervene(action)


def test_a_pause_can_protect_held_choices_until_acceptance_completes_the_batch() -> (
    None
):
    saved = replace(objective(), performances=2)
    pending = BatchAuthority(saved, PAIR, (pair("a", Status.UNCERTAIN),))
    paused = pending.intervene(BatchIntervention.PAUSE)
    complete = replace(paused, operations=(pair("a", Status.ACCEPTED),))
    assert complete.closed and complete.interventions == ()
    with pytest.raises(ValueError, match="Batch complete"):
        complete.require_request(PAIR)
    with pytest.raises(ValueError, match="delegation"):
        BatchAuthority(saved, last_intervention=BatchIntervention.PAUSE)


@pytest.mark.parametrize("outcome", [Status.ACCEPTED, Status.REJECTED])
def test_late_evidence_changes_progress_but_never_revives_a_stopped_batch(
    outcome: Status,
) -> None:
    pending = BatchAuthority(
        replace(objective(), performances=2), PAIR, (pair("a", Status.UNCERTAIN),)
    )
    stopped = pending.intervene(BatchIntervention.STOP)
    assert not stopped.complete and stopped.usage == Usage(2, 0, 2)
    resolved = replace(stopped, operations=(pair("a", outcome),))
    assert resolved.complete is (outcome is Status.ACCEPTED)
    assert resolved.usage.remaining == (0 if resolved.complete else 2)
    for batch in (stopped, resolved):
        assert batch.closed and batch.interventions == ()
        with pytest.raises(ValueError, match="stopped"):
            batch.require_request(PAIR)
        for action in BatchIntervention:
            with pytest.raises(ValueError, match="unavailable"):
                batch.intervene(action)
