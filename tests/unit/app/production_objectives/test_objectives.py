"""The objective use cases need no access to the ledger, provider or listener."""

from dataclasses import FrozenInstanceError
from unittest.mock import Mock

import pytest

from bible_music.app.production_objectives.commands import (
    SaveProductionObjectiveCommand,
)
from bible_music.app.production_objectives.objectives import (
    InspectProductionObjective,
    SaveProductionObjective,
)
from bible_music.app.production_objectives.ports.outbound import (
    GeneratorPreference,
    ObjectiveReader,
    ObjectiveWriter,
)
from bible_music.app.production_objectives.queries import (
    InspectProductionObjectiveQuery,
)
from bible_music.app.production_objectives.views import (
    GeneratorView,
    ObjectiveInspectionView,
    ProductionObjectiveView,
)
from bible_music.app.views import ArrangementRevisionView, SongPassageView
from bible_music.domain.arrangement import ArrangementRevision
from bible_music.domain.generation_request import GeneratorIdentity
from bible_music.domain.production_objective import ProductionObjective
from bible_music.domain.scripture import (
    PassagePlanRevision,
    ScriptureRange,
    SongPassage,
)

pytestmark = [pytest.mark.unit, pytest.mark.q2]
SONG = SongPassage(PassagePlanRevision("plan", "2"), ScriptureRange("edition", 4, 9))
APPROVAL = ArrangementRevision("folk", "1")
STUDIO = GeneratorIdentity("studio", "song", "o2")


def test_save_returns_the_exact_recorded_intention() -> None:
    writer = Mock(spec_set=ObjectiveWriter)
    saved = SaveProductionObjective(writer)(
        SaveProductionObjectiveCommand(SONG, APPROVAL, STUDIO, 5, automatic_review=True)
    )
    writer.save_objective.assert_called_once_with(
        ProductionObjective.reconstitute(
            saved.objective_id, SONG, APPROVAL, STUDIO, 5, True
        )
    )
    assert saved == ProductionObjectiveView(
        saved.objective_id,
        SongPassageView("plan", "2", "edition", 4, 9),
        ArrangementRevisionView("folk", "1"),
        GeneratorView("studio", "song", "o2"),
        5,
        True,
    )


def test_reopening_keeps_the_saved_generator_separate_from_the_current_choice() -> None:
    reader = Mock(spec_set=ObjectiveReader)
    reader.latest_objective.return_value = ProductionObjective.reconstitute(
        "batch", SONG, APPROVAL, STUDIO, 5, False
    )
    preference = Mock(spec_set=GeneratorPreference)
    preference.current.return_value = GeneratorIdentity("local", "speech")
    result = InspectProductionObjective(reader, preference)(
        InspectProductionObjectiveQuery(SONG)
    )
    reader.latest_objective.assert_called_once_with(SONG)
    assert result.preferred == GeneratorView("local", "speech", None)
    assert result.saved == ProductionObjectiveView(
        "batch",
        SongPassageView("plan", "2", "edition", 4, 9),
        ArrangementRevisionView("folk", "1"),
        GeneratorView("studio", "song", "o2"),
        5,
        False,
    )


def test_a_preference_alone_establishes_no_objective() -> None:
    reader = Mock(spec_set=ObjectiveReader)
    reader.latest_objective.return_value = None
    preference = Mock(spec_set=GeneratorPreference)
    preference.current.return_value = STUDIO
    result = InspectProductionObjective(reader, preference)(
        InspectProductionObjectiveQuery(SONG)
    )
    assert result.saved is None
    assert result.preferred == GeneratorView("studio", "song", "o2")


def test_invalid_count_fails_before_writing() -> None:
    writer = Mock(spec_set=ObjectiveWriter)
    with pytest.raises(ValueError, match="positive whole"):
        SaveProductionObjective(writer)(
            SaveProductionObjectiveCommand(SONG, APPROVAL, STUDIO, 0, False)
        )
    writer.save_objective.assert_not_called()


def test_the_editor_receives_immutable_choices_and_saved_terms() -> None:
    command = SaveProductionObjectiveCommand(SONG, APPROVAL, STUDIO, 5, True)
    query = InspectProductionObjectiveQuery(SONG)
    saved = SaveProductionObjective(Mock())(command)
    inspection = ObjectiveInspectionView(saved.generator, saved)
    for value, field in (
        (command, "generator"),
        (query, "song"),
        (saved, "performances"),
        (inspection, "saved"),
        (saved.generator, "model"),
    ):
        with pytest.raises(FrozenInstanceError):
            setattr(value, field, None)
