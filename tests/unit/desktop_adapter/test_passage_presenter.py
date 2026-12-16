from copy import replace
from typing import NamedTuple
from unittest.mock import Mock

import pytest

from bible_music.desktop_adapter.passage_presenter import (
    Boundary,
    PassageChoices,
    PassageGateway,
    PassagePresenter,
    PassagePreview,
    PassageVm,
    Source,
)

pytestmark = [pytest.mark.unit, pytest.mark.q2]

SOURCE = Source("Studio", "Example 1:1", "1 We sing. We listen. We answer.")
CHOICES = (
    Boundary(2, "After sing."),
    Boundary(4, "After listen."),
)
PLAN = PassagePreview("Sing and listen.", CHOICES, valid=True)
SUGGESTION = PassagePreview("Two songs.", CHOICES, cuts=frozenset({4}), valid=True)


class Planning(NamedTuple):
    presenter: PassagePresenter[str]
    gateway: Mock
    views: list[PassageVm]


@pytest.fixture
def planning() -> Planning:
    gateway = Mock(spec_set=PassageGateway)
    presenter = PassagePresenter[str](gateway)
    views: list[PassageVm] = []
    presenter.vm.subscribe(views.append)
    return Planning(presenter, gateway, views)


def test_manual_preview_and_delegation_are_separate_even_without_pins(
    planning: Planning,
) -> None:
    presenter, gateway, views = planning
    assert not views[-1].save_enabled
    presenter.edit(SOURCE)
    presenter.preview()
    choices, show, _ = gateway.preview.call_args.args
    gateway.propose.assert_not_called()
    assert choices == PassageChoices(SOURCE)
    show(PLAN)
    assert views[-1].description == "Sing and listen."
    assert views[-1].save_enabled

    presenter.propose()
    assert views[-1].busy and not views[-1].save_enabled
    choices, show, _ = gateway.propose.call_args.args
    assert choices == PassageChoices(SOURCE)
    show(SUGGESTION)
    assert not views[-1].busy and views[-1].save_enabled
    assert views[-1].description == "Two songs."
    available, suggested = views[-1].boundaries
    assert not available.pinned and not available.proposed
    assert suggested.position == 4 and suggested.proposed and not suggested.pinned
    assert "Artist proposed" in suggested.label


def test_preview_keeps_all_cuts_but_only_pins_survive_another_proposal(
    planning: Planning,
) -> None:
    presenter, gateway, views = planning
    presenter.edit(SOURCE)
    presenter.propose()
    gateway.propose.call_args.args[1](SUGGESTION)
    presenter.pin(2)
    assert not views[-1].save_enabled
    assert views[-1].boundaries[0].pinned
    assert views[-1].boundaries[1].proposed
    presenter.preview()
    choices, show, _ = gateway.preview.call_args.args
    assert choices == PassageChoices(SOURCE, frozenset({2}), frozenset({4}))
    show(SUGGESTION)

    presenter.propose()
    choices, show, _ = gateway.propose.call_args.args
    assert choices == PassageChoices(SOURCE, pins=frozenset({2}))
    show(PLAN)
    assert views[-1].boundaries[0].pinned
    assert not views[-1].boundaries[1].proposed


def test_pinning_and_removing_suggestions_are_independent(planning: Planning) -> None:
    presenter, gateway, views = planning
    presenter.edit(SOURCE)
    presenter.propose()
    gateway.propose.call_args.args[1](
        PassagePreview("Three songs.", CHOICES, cuts=frozenset({2, 4}), valid=True)
    )
    presenter.pin(4)
    assert views[-1].boundaries[1].pinned
    assert not views[-1].boundaries[1].proposed
    presenter.remove(2)
    assert not views[-1].boundaries[0].proposed
    presenter.propose()
    choices, show, _ = gateway.propose.call_args.args
    assert choices == PassageChoices(SOURCE, pins=frozenset({4}))
    show(PLAN)
    presenter.remove(4)
    assert not views[-1].save_enabled
    presenter.preview()
    assert gateway.preview.call_args.args[0] == PassageChoices(SOURCE)


def test_save_delivers_the_exact_inspected_choices_and_success_only_once(
    planning: Planning,
) -> None:
    presenter, gateway, views = planning
    saved: list[str] = []
    presenter.saved.subscribe(saved.append)
    presenter.edit(SOURCE)
    presenter.save()
    gateway.save.assert_not_called()
    presenter.preview()
    gateway.preview.call_args.args[1](PLAN)
    presenter.pin(2)
    presenter.propose()
    gateway.propose.call_args.args[1](SUGGESTION)

    presenter.save()
    choices, success, _ = gateway.save.call_args.args
    assert choices == PassageChoices(SOURCE, frozenset({2}), frozenset({4}))
    assert views[-1].busy and not views[-1].save_enabled
    presenter.save()
    gateway.save.assert_called_once()
    gateway.propose.assert_called_once()
    success("saved plan")
    assert not views[-1].busy and not views[-1].save_enabled
    presenter.saved.subscribe(saved.append)
    assert saved == ["saved plan"]


def test_failed_replacement_drops_stale_suggestions_and_preserves_the_pins(
    planning: Planning,
) -> None:
    presenter, gateway, views = planning
    presenter.edit(SOURCE)
    presenter.preview()
    gateway.preview.call_args.args[1](PLAN)
    presenter.pin(2)
    presenter.propose()
    gateway.propose.call_args.args[1](SUGGESTION)
    presenter.propose()
    assert "Two songs" not in views[-1].description
    gateway.propose.call_args.args[2]("Artist unavailable.")
    assert views[-1].description == "Artist unavailable."
    assert not views[-1].busy and not views[-1].save_enabled
    presenter.save()
    gateway.save.assert_not_called()
    presenter.preview()
    choices, show, _ = gateway.preview.call_args.args
    assert choices == PassageChoices(SOURCE, pins=frozenset({2}))
    show(PLAN)
    assert views[-1].save_enabled


def test_an_ending_policy_change_preserves_pins_and_flags_conflicts(
    planning: Planning,
) -> None:
    presenter, gateway, views = planning
    presenter.edit(SOURCE)
    presenter.preview()
    gateway.preview.call_args.args[1](PLAN)
    presenter.pin(2)
    presenter.propose()
    gateway.propose.call_args.args[1](SUGGESTION)
    stricter = replace(SOURCE, require_verse_end=True)
    presenter.edit(stricter)
    assert not views[-1].save_enabled
    presenter.preview()
    choices, show, _ = gateway.preview.call_args.args
    assert choices == PassageChoices(stricter, frozenset({2}), frozenset({4}))
    show(PassagePreview("Conflicting cuts.", CHOICES, cuts=frozenset({4})))
    assert not views[-1].save_enabled
    assert views[-1].boundaries[0].pinned


def test_the_selected_endpoint_applies_to_preview_proposal_and_approval(
    planning: Planning,
) -> None:
    presenter, gateway, views = planning
    presenter.edit(SOURCE)
    presenter.preview()
    gateway.preview.call_args.args[1](
        PassagePreview(
            "Choose an endpoint", CHOICES, endpoints=CHOICES, needs_selection=True
        )
    )
    assert views[-1].endpoints == CHOICES
    assert not views[-1].cuts_enabled
    presenter.choose_endpoint(4)
    choices, show, _ = gateway.preview.call_args.args
    assert choices == PassageChoices(SOURCE, source_stop=4)
    show(PLAN)
    assert views[-1].cuts_enabled
    assert views[-1].source_stop == 4
    presenter.propose()
    assert gateway.propose.call_args.args[0] == choices
    gateway.propose.call_args.args[1](PLAN)
    presenter.save()
    assert gateway.save.call_args.args[0] == choices


def test_close_waits_for_the_current_request_and_ignores_edits_or_another_request(
    planning: Planning,
) -> None:
    presenter, gateway, views = planning
    presenter.edit(SOURCE)
    presenter.propose()
    presenter.edit(Source())
    presenter.preview()
    presenter.propose()
    gateway.preview.assert_not_called()
    gateway.propose.assert_called_once()
    assert not presenter.request_close()
    assert views[-1].busy and not views[-1].closed
    gateway.propose.call_args.args[2]("Unable to reach the artist.")
    assert views[-1].closed and not views[-1].busy
    assert presenter.request_close()


@pytest.mark.parametrize("action", ["preview", "propose"])
def test_an_empty_reference_is_actionable_before_requesting_a_plan(
    planning: Planning, action: str
) -> None:
    presenter, gateway, views = planning
    getattr(presenter, action)()
    assert views[-1].description == "Enter a Scripture range."
    assert not views[-1].busy
    gateway.propose.assert_not_called()
    gateway.preview.assert_not_called()


def test_a_close_while_saving_finishes_the_write_without_reopening_the_song(
    planning: Planning,
) -> None:
    presenter, gateway, views = planning
    saved: list[str] = []
    presenter.saved.subscribe(saved.append)
    presenter.edit(SOURCE)
    presenter.preview()
    gateway.preview.call_args.args[1](PLAN)
    presenter.save()
    assert not presenter.request_close()
    gateway.save.call_args.args[1]("plan")
    assert views[-1].closed
    assert not saved


@pytest.mark.parametrize(
    "change",
    [
        replace(SOURCE, reference="Example 1:2"),
        replace(SOURCE, reference="Another 1:1"),
        replace(SOURCE, text="1 A new song."),
        replace(SOURCE, text="1 Yesterday."),
    ],
)
def test_changing_the_source_clears_the_endpoint_pins_and_proposals(
    planning: Planning,
    change: Source,
) -> None:
    presenter, gateway, views = planning
    presenter.edit(SOURCE)
    presenter.choose_endpoint(5)
    gateway.preview.call_args.args[1](PLAN)
    presenter.pin(2)
    presenter.propose()
    gateway.propose.call_args.args[1](SUGGESTION)
    presenter.edit(change)
    assert not views[-1].boundaries
    assert not views[-1].save_enabled
    assert views[-1].source_stop is None
    presenter.preview()
    assert gateway.preview.call_args.args[0] == PassageChoices(change)
