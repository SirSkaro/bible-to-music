from contextlib import nullcontext
from dataclasses import replace
from sqlite3 import Connection

import pytest

from bible_music.app.deletion_impact import plan_deletion_confirmation
from bible_music.app.passage_planning.errors import PassageStorageError
from bible_music.app.production_objectives.errors import ObjectiveStorageError
from bible_music.domain.generation_request import GeneratorIdentity
from bible_music.domain.production_objective import ProductionObjective
from bible_music.storage_adapter.production_deletion import SqliteProductionDeletion
from bible_music.storage_adapter.production_objectives import SqliteProductionObjectives
from bible_music.storage_adapter.production_runs import SqliteProductionRuns
from tests.fixtures.approved_song import SONG, TERMINAL, planned_song

pytestmark = [pytest.mark.component, pytest.mark.q1]
GENERATOR = GeneratorIdentity("studio", "song", "o2")


def test_a_later_approval_does_not_retarget_an_objective_or_require_a_run(
    connection: Connection,
) -> None:
    arrangements = planned_song(connection)
    arrangements.save_arrangement(TERMINAL)
    store = SqliteProductionObjectives(lambda: nullcontext(connection))
    assert store.latest_objective(SONG) is None
    objective = ProductionObjective.create(SONG, TERMINAL.revision, GENERATOR, 5, True)
    store.save_objective(objective)
    later = replace(TERMINAL, revision=replace(TERMINAL.revision, revision="next"))
    arrangements.save_arrangement(later)
    assert store.latest_objective(SONG) == objective
    ledger = SqliteProductionRuns(lambda: nullcontext(connection))
    assert ledger.run_for_plan(SONG.plan_revision) is None
    assert ledger.generations(SONG) == ()


@pytest.mark.parametrize("wrong_song", [False, True])
def test_save_checks_the_latest_approval_of_this_exact_song(
    connection: Connection, wrong_song: bool
) -> None:
    arrangements = planned_song(connection)
    arrangements.save_arrangement(TERMINAL)
    store = SqliteProductionObjectives(lambda: nullcontext(connection))
    if wrong_song:
        song = replace(SONG, scripture=replace(SONG.scripture, start=5, stop=7))
    else:
        song = SONG
        arrangements.save_arrangement(
            replace(TERMINAL, revision=replace(TERMINAL.revision, revision="next"))
        )
    objective = ProductionObjective.create(song, TERMINAL.revision, GENERATOR, 1, False)
    with pytest.raises(ValueError, match="latest approval"):
        store.save_objective(objective)
    assert store.latest_objective(SONG) is None


def test_only_the_latest_intention_is_current_but_deletion_must_confirm_both(
    connection: Connection,
) -> None:
    planned_song(connection).save_arrangement(TERMINAL)
    store = SqliteProductionObjectives(lambda: nullcontext(connection))
    deletion = SqliteProductionDeletion(lambda: nullcontext(connection))
    plan = SONG.plan_revision
    first = ProductionObjective.create(SONG, TERMINAL.revision, GENERATOR, 5, True)
    store.save_objective(first)
    previous = plan_deletion_confirmation(
        plan, deletion.preview_passage_plan_deletion(plan)
    )
    second = ProductionObjective.create(
        SONG, TERMINAL.revision, GeneratorIdentity("local", "speech"), 1, False
    )
    store.save_objective(second)
    with pytest.raises(PassageStorageError, match="affected records changed"):
        deletion.delete_passage_plan(plan, previous)
    assert store.latest_objective(SONG) == second
    assert (
        store.latest_objective(
            replace(SONG, scripture=replace(SONG.scripture, edition="other"))
        )
        is None
    )
    impact = deletion.preview_passage_plan_deletion(plan)
    assert impact.objective_ids == (first.objective_id, second.objective_id)
    deletion.delete_passage_plan(plan, plan_deletion_confirmation(plan, impact))
    assert (
        connection.execute("SELECT count(*) FROM production_objectives").fetchone()[0]
        == 0
    )


def test_storage_failure_never_looks_like_an_empty_song(connection: Connection) -> None:
    store = SqliteProductionObjectives(lambda: nullcontext(connection))
    with pytest.raises(ObjectiveStorageError, match="read"):
        store.latest_objective(SONG)
    with pytest.raises(ObjectiveStorageError, match="save"):
        store.save_objective(
            ProductionObjective.create(SONG, TERMINAL.revision, GENERATOR, 1, False)
        )
