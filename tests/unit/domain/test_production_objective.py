"""A fixed batch describes success independently of the capacity to pursue it."""

from dataclasses import FrozenInstanceError

import pytest

from bible_music.domain.arrangement import ArrangementRevision
from bible_music.domain.generation_request import GeneratorIdentity
from bible_music.domain.production_objective import ProductionObjective
from bible_music.domain.scripture import (
    PassagePlanRevision,
    ScriptureRange,
    SongPassage,
)

pytestmark = [pytest.mark.unit, pytest.mark.q2]
SONG = SongPassage(PassagePlanRevision("plan", "1"), ScriptureRange("edition", 0, 3))
APPROVAL = ArrangementRevision("arrangement", "2")
GENERATOR = GeneratorIdentity("studio", "song", "reasoning")


def test_identical_intentions_can_be_distinct_objectives() -> None:
    first = ProductionObjective.create(SONG, APPROVAL, GENERATOR, 5, True)
    second = ProductionObjective.create(SONG, APPROVAL, GENERATOR, 5, True)
    assert first.objective_id and first.objective_id != second.objective_id
    assert first == ProductionObjective.reconstitute(
        first.objective_id, SONG, APPROVAL, GENERATOR, 5, True
    )


@pytest.mark.parametrize("count", [0, -1, 1.5, True])
def test_commissions_must_be_a_positive_whole_number(count: int) -> None:
    with pytest.raises(ValueError, match="positive whole"):
        ProductionObjective.create(SONG, APPROVAL, GENERATOR, count, False)


def test_one_performance_is_enough_and_review_can_be_left_manual() -> None:
    objective = ProductionObjective.create(SONG, APPROVAL, GENERATOR, 1, False)
    assert objective.performances == 1 and objective.automatic_review is False


@pytest.mark.parametrize(
    "field, value",
    [
        ("objective_id", " "),
        ("song", None),
        ("generator", None),
        ("approval", None),
        ("approval", ArrangementRevision(" ", "1")),
        ("approval", ArrangementRevision("a", "")),
        ("automatic_review", 1),
        ("performances", 0),
    ],
)
def test_restoring_an_objective_requires_all_the_original_choices(
    field: str, value: object
) -> None:
    facts = dict(
        objective_id="batch",
        song=SONG,
        approval=APPROVAL,
        generator=GENERATOR,
        performances=3,
        automatic_review=False,
    )
    facts[field] = value
    with pytest.raises(ValueError, match=r"objective|Choose"):
        ProductionObjective.reconstitute(**facts)


def test_a_saved_batch_cannot_be_retargeted_in_place() -> None:
    objective = ProductionObjective.create(SONG, APPROVAL, GENERATOR, 5, False)
    with pytest.raises(FrozenInstanceError):
        objective.performances = 6
