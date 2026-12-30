"""A saved intention becomes authority only on explicit delegation."""

from dataclasses import FrozenInstanceError, replace
from unittest.mock import Mock, create_autospec

import pytest

from bible_music.app.generation.commands import (
    CommissionNextRequestCommand,
    DelegateBatchCommand,
    InterveneInBatchCommand,
)
from bible_music.app.generation.delegation import (
    CommissionNextRequest,
    DelegateBatch,
    InspectBatch,
    InterveneInBatch,
)
from bible_music.app.generation.errors import GenerationRejected
from bible_music.app.generation.generation import (
    FreeGenerator,
    GeneratorSelection,
    PreviewedGenerator,
)
from bible_music.app.generation.ports.outbound import BatchLedger
from bible_music.app.generation.queries import InspectBatchQuery
from bible_music.domain.generation_progress import GenerationProgress, GenerationReport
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
    ProductionRun,
    RequestPrice,
    Reservation,
    RunLimits,
    Status,
)
from bible_music.domain.usd import USD
from tests.fixtures.approved_song import SONG, TERMINAL, rendered

pytestmark = [pytest.mark.unit, pytest.mark.q2]
REQUEST = rendered()
OBJECTIVE = ProductionObjective.create(
    SONG, TERMINAL.revision, REQUEST.generator, 4, True
)
KEY = OBJECTIVE.objective_id
TERMS = GenerationQuote(REQUEST, Generation(SONG, 2), RequestPrice(USD(90)))
LIMITS = RunLimits(USD(200), 5, 0)


class Studio:
    def __init__(self) -> None:
        self.ledger = create_autospec(BatchLedger, instance=True, spec_set=True)
        self.ledger.batch_snapshot.return_value = BatchAuthority(OBJECTIVE), None
        self.approvals = Mock()
        self.approvals.latest_arrangement.return_value = TERMINAL
        self.preference = Mock()
        self.preference.current.return_value = REQUEST.generator
        self.singer = Mock()
        self.singer.prepare.return_value = REQUEST
        self.singer.identity.return_value = REQUEST.generator
        self.singer.performance_count.return_value = 2
        self.singer.preview_price.return_value = TERMS.price
        self.singer.check_price.return_value = TERMS.price
        self.selection = GeneratorSelection(
            self.preference,
            (PreviewedGenerator(self.singer, self.singer),),
            max_ledger_amount=USD(500),
        )
        self.inspect = InspectBatch(self.approvals, self.ledger, self.selection)
        self.takes = Mock()


def test_show_the_whole_request_and_the_batch_before_delegation() -> None:
    studio = Studio()
    view = studio.inspect(InspectBatchQuery(SONG, KEY))
    assert (
        view.authority.objective_id,
        view.authority.commissioned,
        view.authority.held,
        view.authority.remaining,
    ) == (
        KEY,
        0,
        0,
        4,
    )
    assert not view.authority.delegated and not view.authority.closed
    assert view.offer.confirmation and view.offer.eligible
    assert view.offer.preview.lyrics == REQUEST.lyrics
    assert (
        view.offer.performances,
        view.offer.price_billionths,
        view.offer.price_basis,
    ) == (2, 90, "maximum")
    studio.singer.check_price.assert_not_called()
    studio.ledger.admit_delegated.assert_not_called()


def test_delegate_accepts_the_discount_and_submits_only_the_admitted_quote() -> None:
    studio = Studio()
    consent = studio.inspect(InspectBatchQuery(SONG, KEY)).offer.confirmation
    discount = replace(TERMS, price=RequestPrice(USD(45)))
    studio.singer.check_price.return_value = discount.price
    run = ProductionRun.create(LIMITS)
    studio.ledger.admit_delegated.return_value = run
    report = GenerationReport(Evidence(Status.ACCEPTED, "job"))
    studio.singer.submit_quoted.return_value = report, ()
    operation = PaidOperation(Reservation("first", discount.price, TERMS.work))
    studio.ledger.record_progress.return_value = GenerationProgress(
        run.run_id, REQUEST, operation
    ).advance(report)
    delegate = DelegateBatch(
        studio.approvals, studio.ledger, studio.selection, studio.takes
    )
    result = delegate(DelegateBatchCommand(SONG, KEY, "first", 5, USD(200), consent))
    assert result.calculated_billionths == 45
    studio.singer.check_price.assert_called_once_with(REQUEST, 2)
    studio.ledger.admit_delegated.assert_called_once_with(
        discount, LIMITS, "first", objective_id=KEY, delegation=TERMS
    )
    studio.singer.submit_quoted.assert_called_once_with(run.run_id, "first", discount)
    studio.ledger.record_progress.assert_called_once_with(run.run_id, "first", report)


def test_next_uses_the_existing_run_and_delegation_without_amending_either() -> None:
    studio = Studio()
    run = ProductionRun.create(LIMITS)
    studio.ledger.batch_snapshot.return_value = BatchAuthority(OBJECTIVE, TERMS), run
    view = studio.inspect(InspectBatchQuery(SONG, KEY))
    assert view.authority.delegated and view.offer.confirmation is None
    assert view.offer.allowance.remaining == 5
    studio.ledger.admit_delegated.return_value = run
    report = GenerationReport(Evidence(Status.UNCERTAIN))
    studio.singer.submit_quoted.return_value = report, ()
    operation = PaidOperation(Reservation("another", TERMS.price, TERMS.work))
    studio.ledger.record_progress.return_value = GenerationProgress(
        run.run_id, REQUEST, operation
    ).advance(report)
    commission = CommissionNextRequest(
        studio.approvals, studio.ledger, studio.selection, studio.takes
    )
    result = commission(CommissionNextRequestCommand(SONG, KEY, "another"))
    assert result.status == "UNCERTAIN" and result.held_billionths == 90
    studio.ledger.admit_delegated.assert_called_once_with(
        TERMS, LIMITS, "another", objective_id=KEY, delegation=None
    )
    studio.singer.submit_quoted.assert_called_once_with(run.run_id, "another", TERMS)


@pytest.mark.parametrize(
    ("change", "reason"),
    [
        ("approval", "latest approved"),
        ("input", "changed"),
        ("generator", "unavailable"),
        ("objective", "changed"),
        ("attempts", "attempts"),
        ("budget", "budget"),
        ("pair", "requires 2"),
        ("unpriced", "No price"),
        ("delegated", "already"),
    ],
)
def test_delegation_stops_before_the_online_check_when_terms_no_longer_fit(
    change: str, reason: str
) -> None:
    studio = Studio()
    consent = studio.inspect(InspectBatchQuery(SONG, KEY)).offer.confirmation
    command = DelegateBatchCommand(SONG, KEY, "first", 5, USD(200), consent)
    match change:
        case "approval":
            studio.approvals.latest_arrangement.return_value = None
        case "input":
            studio.singer.prepare.return_value = replace(
                REQUEST, lyrics="Different words"
            )
        case "generator":
            studio.preference.current.return_value = replace(
                REQUEST.generator, engine="other"
            )
        case "objective":
            command = replace(command, objective_id="different")
            studio.ledger.batch_snapshot.return_value = (
                BatchAuthority(replace(OBJECTIVE, objective_id="different")),
                None,
            )
        case "attempts":
            command = replace(command, attempts_per_song=1)
        case "budget":
            command = replace(command, budget=USD(89))
        case "pair":
            studio.ledger.batch_snapshot.return_value = (
                BatchAuthority(replace(OBJECTIVE, performances=1)),
                None,
            )
        case "unpriced":
            studio.singer.preview_price.return_value = None
        case "delegated":
            studio.ledger.batch_snapshot.return_value = (
                BatchAuthority(OBJECTIVE, TERMS),
                ProductionRun.create(LIMITS),
            )
    with pytest.raises((GenerationRejected, ValueError), match=reason):
        DelegateBatch(studio.approvals, studio.ledger, studio.selection, studio.takes)(
            command
        )
    studio.singer.check_price.assert_not_called()
    studio.ledger.admit_delegated.assert_not_called()
    studio.singer.submit_quoted.assert_not_called()


@pytest.mark.parametrize(
    ("price", "reason"),
    [
        (None, "Price check unavailable"),
        (RequestPrice(USD(91)), "ceiling"),
        (RequestPrice(USD(89), PriceBasis.ESTIMATE), "basis changed"),
    ],
)
def test_a_new_checked_price_can_block_an_existing_delegation(
    price: RequestPrice | None, reason: str
) -> None:
    studio = Studio()
    studio.ledger.batch_snapshot.return_value = (
        BatchAuthority(OBJECTIVE, TERMS),
        ProductionRun.create(LIMITS),
    )
    studio.singer.check_price.return_value = price
    with pytest.raises((GenerationRejected, ValueError), match=reason):
        CommissionNextRequest(
            studio.approvals, studio.ledger, studio.selection, studio.takes
        )(CommissionNextRequestCommand(SONG, KEY, "next"))
    studio.ledger.admit_delegated.assert_not_called()
    studio.singer.submit_quoted.assert_not_called()


@pytest.mark.parametrize("run", [None, ProductionRun.create(LIMITS)])
def test_existing_run_capacity_cannot_start_an_unsanctioned_batch(
    run: ProductionRun | None,
) -> None:
    studio = Studio()
    studio.ledger.batch_snapshot.return_value = BatchAuthority(OBJECTIVE), run
    with pytest.raises(GenerationRejected, match="Delegate"):
        CommissionNextRequest(
            studio.approvals, studio.ledger, studio.selection, studio.takes
        )(CommissionNextRequestCommand(SONG, KEY, "next"))
    studio.singer.check_price.assert_not_called()
    studio.ledger.admit_delegated.assert_not_called()


@pytest.mark.parametrize(
    ("change", "reason"),
    [
        ("pair", "requires 2"),
        ("held", "awaiting acceptance"),
        ("approval", "latest approved"),
        ("unknown", "No price"),
        ("run", "budget"),
    ],
)
def test_inspection_explains_the_refusal_without_losing_progress(
    change: str, reason: str
) -> None:
    studio = Studio()
    batch = BatchAuthority(OBJECTIVE)
    run = ProductionRun.create(LIMITS)
    match change:
        case "pair":
            batch = BatchAuthority(replace(OBJECTIVE, performances=1))
        case "held":
            held = PaidOperation(Reservation("hold", TERMS.price, TERMS.work))
            batch = BatchAuthority(replace(OBJECTIVE, performances=2), TERMS, (held,))
        case "approval":
            studio.approvals.latest_arrangement.return_value = None
        case "unknown":
            studio.singer.preview_price.return_value = None
        case "run":
            run = ProductionRun.create(replace(LIMITS, budget=USD(89)))
    studio.ledger.batch_snapshot.return_value = batch, run
    view = studio.inspect(InspectBatchQuery(SONG, KEY))
    assert reason in view.offer.refusal
    assert view.offer.confirmation is None
    if change == "held":
        assert (
            view.authority.commissioned,
            view.authority.held,
            view.authority.remaining,
        ) == (0, 2, 0)
    studio.singer.check_price.assert_not_called()


def test_even_free_generation_needs_delegation_and_spends_attempts() -> None:
    studio = Studio()
    selection = GeneratorSelection(
        studio.preference, (FreeGenerator(studio.singer),), max_ledger_amount=USD(0)
    )
    view = InspectBatch(studio.approvals, studio.ledger, selection)(
        InspectBatchQuery(SONG, KEY)
    )
    assert view.offer.price_billionths == 0 and view.offer.confirmation
    terms = replace(TERMS, price=RequestPrice(USD(0)))
    run = ProductionRun.create(LIMITS)
    studio.ledger.admit_delegated.return_value = run
    studio.singer.submit.side_effect = GenerationRejected("No voice")
    with pytest.raises(GenerationRejected, match="No voice"):
        DelegateBatch(studio.approvals, studio.ledger, selection, studio.takes)(
            DelegateBatchCommand(
                SONG, KEY, "spoken", 5, USD(200), view.offer.confirmation
            )
        )
    studio.ledger.admit_delegated.assert_called_once_with(
        terms, LIMITS, "spoken", objective_id=KEY, delegation=terms
    )
    studio.singer.submit.assert_called_once_with(run.run_id, "spoken", REQUEST)
    studio.ledger.reject_unsubmitted.assert_called_once_with(
        run.run_id, "spoken", terms
    )
    studio.singer.check_price.assert_not_called()


def test_batch_requests_and_the_inspected_authority_cannot_be_retargeted() -> None:
    query = InspectBatchQuery(SONG, KEY)
    view = Studio().inspect(query)
    start = DelegateBatchCommand(
        SONG, KEY, "first", 5, USD(200), view.offer.confirmation
    )
    commission = CommissionNextRequestCommand(SONG, KEY, "second")
    for value in (query, view.authority, start, commission):
        with pytest.raises(FrozenInstanceError):
            value.objective_id = "other"


def test_reopening_with_a_higher_catalog_preview_can_still_check_a_saved_discount() -> (
    None
):
    studio = Studio()
    discount = replace(TERMS, price=RequestPrice(USD(45)))
    affordable = ProductionRun.create(replace(LIMITS, budget=USD(45)))
    studio.ledger.batch_snapshot.return_value = (
        BatchAuthority(OBJECTIVE, discount),
        affordable,
    )
    view = studio.inspect(InspectBatchQuery(SONG, KEY))
    assert view.offer.eligible and view.offer.price_billionths == 45
    studio.singer.check_price.return_value = RequestPrice(USD(44))
    studio.ledger.admit_delegated.side_effect = ValueError(
        "Workspace recording limit reached."
    )
    with pytest.raises(ValueError, match="recording limit"):
        CommissionNextRequest(
            studio.approvals, studio.ledger, studio.selection, studio.takes
        )(CommissionNextRequestCommand(SONG, KEY, "next"))
    studio.ledger.admit_delegated.assert_called_once_with(
        replace(TERMS, price=RequestPrice(USD(44))),
        affordable.limits,
        "next",
        objective_id=KEY,
        delegation=None,
    )
    studio.singer.submit_quoted.assert_not_called()


@pytest.mark.parametrize("confirmation", ["", "unrecognized"])
def test_missing_or_unrecognized_consent_cannot_start_the_batch(
    confirmation: str,
) -> None:
    studio = Studio()
    delegate = DelegateBatch(
        studio.approvals, studio.ledger, studio.selection, studio.takes
    )
    with pytest.raises(GenerationRejected, match="terms changed"):
        delegate(DelegateBatchCommand(SONG, KEY, "first", 5, USD(200), confirmation))
    studio.singer.check_price.assert_not_called()
    studio.ledger.admit_delegated.assert_not_called()


def test_intervention_needs_only_local_authority_and_prevents_online_price_checks() -> (
    None
):
    studio = Studio()
    held = PaidOperation(Reservation("first", TERMS.price, TERMS.work))
    paused = BatchAuthority(OBJECTIVE, TERMS, (held,)).intervene(
        BatchIntervention.PAUSE
    )
    writer = Mock()
    writer.intervene.return_value = paused
    change = InterveneInBatch(writer)
    command = InterveneInBatchCommand(SONG, KEY, BatchIntervention.PAUSE)
    receipt = change(command)
    writer.intervene.assert_called_once_with(SONG, KEY, BatchIntervention.PAUSE)
    assert not receipt.closed and receipt.interventions == ("resume", "stop")
    assert (
        receipt.objective_id,
        receipt.commissioned,
        receipt.held,
        receipt.remaining,
    ) == (KEY, 0, 2, 2)
    studio.ledger.batch_snapshot.return_value = paused, ProductionRun.create(LIMITS)
    view = studio.inspect(InspectBatchQuery(SONG, KEY))
    assert view.authority == receipt and view.offer.refusal == "Batch paused."
    with pytest.raises(ValueError, match="paused"):
        CommissionNextRequest(
            studio.approvals, studio.ledger, studio.selection, studio.takes
        )(CommissionNextRequestCommand(SONG, KEY, "second"))
    studio.singer.check_price.assert_not_called()
    studio.ledger.admit_delegated.assert_not_called()
    studio.approvals.latest_arrangement.return_value = None
    assert studio.inspect(InspectBatchQuery(SONG, KEY)).offer.refusal == "Batch paused."


def test_a_stopped_batch_can_be_replaced_even_when_price_is_unavailable() -> None:
    studio = Studio()
    stopped = BatchAuthority(OBJECTIVE, TERMS).intervene(BatchIntervention.STOP)
    studio.ledger.batch_snapshot.return_value = stopped, ProductionRun.create(LIMITS)
    studio.singer.preview_price.return_value = None
    view = studio.inspect(InspectBatchQuery(SONG, KEY))
    assert view.authority.closed and not view.authority.interventions
    assert view.offer.refusal == "Batch stopped permanently."
    assert view.offer.confirmation is None


def test_inspecting_a_paused_batch_shows_the_original_input_even_after_a_generator_change() -> (
    None
):
    studio = Studio()
    paused = BatchAuthority(OBJECTIVE, TERMS).intervene(BatchIntervention.PAUSE)
    studio.ledger.batch_snapshot.return_value = paused, ProductionRun.create(LIMITS)
    studio.preference.current.return_value = replace(REQUEST.generator, model="next")
    view = studio.inspect(InspectBatchQuery(SONG, KEY))
    assert view.offer.preview.lyrics == REQUEST.lyrics
    assert view.offer.preview.model == REQUEST.generator.model
    assert view.offer.refusal == "Batch paused."
    studio.preference.current.assert_not_called()


def test_resuming_lifts_only_the_pause_and_reports_a_new_run_shortfall() -> None:
    studio = Studio()
    paused = BatchAuthority(OBJECTIVE, TERMS).intervene(BatchIntervention.PAUSE)
    resumed = paused.intervene(BatchIntervention.RESUME)
    run = ProductionRun.create(replace(LIMITS, budget=USD(89)))
    studio.ledger.batch_snapshot.return_value = resumed, run
    view = studio.inspect(InspectBatchQuery(SONG, KEY))
    assert view.authority.interventions == ("pause", "stop")
    assert view.offer.price_billionths == 90
    assert "budget" in view.offer.refusal
    studio.singer.check_price.assert_not_called()
