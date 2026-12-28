from copy import replace

import pytest

from bible_music.desktop_adapter.generation_presenter import (
    Allowance,
    GenerationConsent,
    GenerationInspection,
    GenerationState,
    HistoryEntry,
    Offer,
)
from tests.fixtures.generation_presentations import PREVIEW, completed_generation

pytestmark = [pytest.mark.unit, pytest.mark.q2]


def test_reopening_shows_outstanding_work_when_generation_is_unavailable() -> None:
    earlier = replace(completed_generation(()), pending=1, outstanding=True)
    lost = replace(earlier, operation_id="lost")
    done = replace(completed_generation(("take",)), operation_id="recent")
    unavailable = Offer(
        "unavailable", 0, None, None, refusal="Choose another generator."
    )
    state = GenerationState().inspected(
        GenerationInspection(
            unavailable,
            (
                HistoryEntry(earlier, can_resume=True),
                HistoryEntry(lost, can_resume=False),
                HistoryEntry(done, can_resume=False),
            ),
        )
    )
    view = state.view(busy=False)
    assert view.operation_labels == (
        "Outstanding · Request operation",
        "Outstanding · Request lost",
        "Finished · Request recent",
    )
    assert view.selected == 1
    assert "Restore the original generator" in view.progress
    assert not view.can_resume
    assert not view.generate_enabled


def test_pending_work_does_not_claim_the_attempt_was_used_or_the_money_spent() -> None:
    held = replace(
        completed_generation(()),
        status="UNCERTAIN",
        charge_billionths=None,
        held_billionths=2_600_000_000,
        awaiting_results=True,
        outstanding=True,
    )
    assert held.outcome == "Generation pending"
    assert "Acceptance unknown · $2.60 reserved · Awaiting results" in held.progress


def test_rejected_generation_shows_the_released_reservation() -> None:
    refused = replace(
        completed_generation(()),
        status=b"REJECTED".decode(),
        charge_billionths=None,
    )
    assert refused.outcome == "Generation rejected · reservation released"
    assert "Rejected · reservation released" in refused.progress
    assert "0 of 1 recording saved" in refused.progress


def test_the_recording_failure_remains_visible_in_history() -> None:
    failed = replace(completed_generation(()), failures=("Recording expired.",))
    assert "Recording expired." in failed.progress
    assert "Recording expired." in failed.outcome


def test_retrieval_counts_the_recordings_still_pending() -> None:
    both = replace(completed_generation((), 2), pending=2, outstanding=True)
    assert "2 recordings to retrieve" in both.progress


def test_a_zero_quote_still_requires_inspection() -> None:
    offer = Offer(b"quoted".decode(), 1, 0, None, preview=PREVIEW, confirmation="zero")
    state = GenerationState().inspected(GenerationInspection(offer, ()))
    view = state.view(busy=False)
    assert view.generate_label == "Authorize 1 performance · up to $0.00"
    assert not view.generate_enabled
    assert state.consent() is None
    reviewed = state.inspect_request(True)
    assert reviewed.view(busy=False).generate_enabled
    assert reviewed.consent() == GenerationConsent(3, 0, "zero")


def test_an_estimate_warns_that_the_actual_charge_can_differ() -> None:
    basis = b"estimate".decode()
    offer = Offer(
        "quoted",
        1,
        45_000_000,
        None,
        preview=PREVIEW,
        confirmation="solo",
        price_basis=basis,
    )
    state = GenerationState(offer=offer).set_cap_cents(5).inspect_request(True)
    view = state.view(busy=False)
    assert view.generate_enabled
    assert view.generate_label == "Authorize 1 performance · $0.045 estimate"
    assert "$0.045 estimate" in view.offer
    assert "maximum" not in view.offer
    assert "actual charge may differ" in view.offer
    assert "over budget" not in view.offer
    offer = replace(
        offer,
        refusal="Insufficient run budget.",
        confirmation=None,
        allowance=Allowance(
            3, 2, 50_000_000, 52_000_000, 0, 0, overrun_billionths=2_000_000
        ),
    )
    view = GenerationState(offer=offer).view(busy=False)
    assert "$0.002 over budget" in view.offer
    assert not view.generate_enabled


def test_settlement_preserves_the_original_estimate_in_history() -> None:
    basis = b"estimate".decode()
    settled = replace(
        completed_generation(()),
        charge_billionths=52_000_000,
        price_basis=basis,
        price_billionths=45_000_000,
    )
    assert "$0.052 settled" in settled.progress
    assert "$0.045 estimate" in settled.progress
    accepted = replace(
        settled,
        status=b"ACCEPTED".decode(),
        charge_billionths=None,
        calculated_billionths=45_000_000,
    )
    assert "$0.045 calculated from the estimate" in accepted.progress
    assert "reserved" not in accepted.progress


def test_a_shortfall_of_one_billionth_is_visible() -> None:
    offer = Offer(
        "quoted",
        1,
        48_000_001,
        Allowance(2, 1, 1_000_000_000, 952_000_000, 0, 48_000_000),
        preview=PREVIEW,
        refusal="Insufficient run budget.",
        price_basis="estimate",
    )
    view = GenerationState(offer=offer).inspect_request(True).view(busy=False)
    assert "$0.048000001 estimate" in view.offer
    assert "$0.048 available" in view.offer
    assert "Insufficient run budget" in view.offer
    assert not view.generate_enabled
    offer = replace(
        offer,
        refusal="Insufficient run budget.",
        confirmation=None,
        allowance=Allowance(
            2, 1, 1_000_000_000, 1_000_000_001, 0, 0, overrun_billionths=1
        ),
    )
    view = GenerationState(offer=offer).view(busy=False)
    assert "$0.000000001 over budget" in view.offer


def test_a_conflicting_zero_receipt_is_visible_alongside_the_original_debit() -> None:
    settled = completed_generation(("one",))
    assert "Conflicting" not in settled.progress
    assert "Conflicting" not in settled.outcome
    disputed = replace(settled, disputed_charge_billionths=0)
    assert "$1.75 settled" in disputed.progress
    assert "Conflicting receipt of $0.00" in disputed.progress
    assert "Conflicting receipt of $0.00" in disputed.outcome


def test_speech_without_a_request_preview_stays_on_the_arrangement() -> None:
    speech = Offer(b"free".decode(), 1, 0, None)
    state = GenerationState(offer=speech).inspect_request(True)
    view = state.view(busy=False)
    assert not view.inspecting
    assert view.speech_available
    assert "1 spoken performance" in view.offer


def test_saved_recordings_do_not_call_for_restoring_a_generator() -> None:
    done = completed_generation(("one",))
    assert "Restore" not in HistoryEntry(done, can_resume=False).progress
    assert "1 of 1 recording saved" in done.progress


def test_clearing_the_selection_leaves_no_request_to_resume() -> None:
    pending = replace(completed_generation(()), pending=1, outstanding=True)
    history = GenerationInspection(
        Offer("free", 1, 0, None), (HistoryEntry(pending, can_resume=True),)
    )
    state = GenerationState().inspected(history)
    assert state.recovery == pending

    cleared = state.select(-1)
    view = cleared.view(busy=False)
    assert view.selected == -1
    assert view.progress == ""
    assert not view.can_resume
    assert cleared.recovery is None


def test_a_new_generation_selects_its_result_over_an_older_pending_request() -> None:
    pending = replace(completed_generation(()), pending=1, outstanding=True)
    offer = Offer("free", 1, 0, None)
    earlier = HistoryEntry(pending, can_resume=True)
    state = GenerationState().inspected(GenerationInspection(offer, (earlier,)))
    new = replace(completed_generation(("new",)), operation_id="new")
    refreshed = state.inspected(
        GenerationInspection(offer, (earlier, HistoryEntry(new, can_resume=False)))
    )
    view = refreshed.view(busy=False)
    assert view.selected == 1
    assert not view.can_resume
    assert "1 of 1 recording saved" in view.progress
    assert refreshed.select(0).recovery == pending


def test_accepted_work_awaiting_results_never_claims_a_release() -> None:
    waiting = replace(
        completed_generation(()),
        status="ACCEPTED",
        charge_billionths=None,
        calculated_billionths=3_000_000_000,
        awaiting_results=True,
        outstanding=True,
    )
    assert waiting.outcome == "Generation pending"
    assert "$3.00 calculated from the maximum" in waiting.progress
    assert "Restore" not in HistoryEntry(waiting, can_resume=True).progress


def test_another_purchase_finishing_preserves_the_selected_status_but_a_changed_offer_needs_review() -> (
    None
):
    selected = completed_generation(("selected",))
    other = replace(selected, operation_id="other", take_ids=("late",))
    offer = Offer("quoted", 1, 10, None, preview=PREVIEW, confirmation="then")
    state = GenerationState(
        offer, (HistoryEntry(selected, False),), 0, inspecting=True, status="Earlier"
    )
    changed = replace(offer, price_billionths=20, confirmation="now")
    updated = state.inspected(GenerationInspection(changed, state.operations))
    refreshed = updated.refreshed(state, {("run", "other"): other})
    assert not refreshed.inspecting
    assert refreshed.status == "Earlier"
    assert refreshed.selection == state.selection
