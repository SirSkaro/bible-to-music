from collections.abc import Callable
from copy import replace
from unittest.mock import Mock

import pytest
from PySide6.QtCore import QThread

from bible_music.app.arranging.commands import ApproveArrangementCommand
from bible_music.app.arranging.errors import ArrangementStorageError
from bible_music.app.arranging.queries import LatestArrangementQuery
from bible_music.app.arranging.views import LatestArrangementView
from bible_music.app.generation.commands import InterveneInBatchCommand
from bible_music.app.generation.queries import InspectBatchQuery
from bible_music.app.generation.views import (
    BatchAuthorityView,
    BatchInspectionView,
    GenerationOfferView,
    OfferKind,
)
from bible_music.app.production_objectives.commands import (
    SaveProductionObjectiveCommand,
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
from bible_music.desktop_adapter.arrangement_gateway import QtArrangementGateway
from bible_music.desktop_adapter.arrangement_presenter import (
    Arrangement,
    Brief,
    Direction,
)
from bible_music.desktop_adapter.generation_presenter import Offer
from bible_music.desktop_adapter.objective_presenter import (
    Batch,
    BatchOffer,
    Generator,
    ObjectiveInspection,
)
from bible_music.domain.arrangement import ArrangementRevision
from bible_music.domain.generation_request import GeneratorIdentity
from bible_music.domain.production_objective import BatchIntervention
from bible_music.domain.scripture import (
    PassagePlanRevision,
    ScriptureRange,
    SongPassage,
)

pytestmark = [pytest.mark.component, pytest.mark.q1]

SONG = SongPassage(PassagePlanRevision("plan", "2"), ScriptureRange("edition", 4, 8))


def test_latest_reads_the_selected_song_off_thread_and_delivers_on_the_gui_thread(
    qt_wait: Callable[[Callable[[], bool]], bool],
) -> None:
    lookups: list[tuple[bool, LatestArrangementQuery]] = []
    results: list[tuple[bool, Arrangement | None]] = []
    errors: list[str] = []

    def latest(query: LatestArrangementQuery) -> LatestArrangementView:
        lookups.append((QThread.isMainThread(), query))
        return LatestArrangementView(None)

    gateway = QtArrangementGateway(
        Mock(),
        Mock(),
        latest,
        Mock(),
        Mock(),
        Mock(),
        inspect_batch=Mock(),
        delegate_batch=Mock(),
        intervene=Mock(),
        commission_next=Mock(),
        inspect_objective=Mock(),
        save_objective=Mock(),
    )
    gateway.latest(
        SONG,
        lambda result: results.append((QThread.isMainThread(), result)),
        errors.append,
    )
    assert qt_wait(lambda: bool(results or errors))
    assert not errors
    assert lookups == [(False, LatestArrangementQuery(SONG))]
    assert results == [(True, None)]


def test_preview_rejects_conflicting_directions_before_it_calls_the_artist(
    qt_wait: Callable[[Callable[[], bool]], bool],
) -> None:
    preview = Mock()
    gateway = QtArrangementGateway(
        preview,
        Mock(),
        Mock(),
        Mock(),
        Mock(),
        Mock(),
        inspect_batch=Mock(),
        delegate_batch=Mock(),
        intervene=Mock(),
        commission_next=Mock(),
        inspect_objective=Mock(),
        save_objective=Mock(),
    )
    errors: list[str] = []
    brief = Brief(
        Direction("Delegated"),
        Direction("Fixed", "Jazz"),
        Direction("Fixed", "Genre: Folk\nQuiet"),
        "Balanced",
        "",
    )
    gateway.preview(SONG, brief, Mock(), errors.append)
    assert qt_wait(lambda: bool(errors))
    assert "Jazz" in errors[0] and "Folk" in errors[0]
    preview.assert_not_called()


def test_approval_reports_storage_failure_for_the_displayed_proposal(
    qt_wait: Callable[[Callable[[], bool]], bool],
) -> None:
    approve = Mock(side_effect=ArrangementStorageError("Could not save."))
    gateway = QtArrangementGateway(
        Mock(),
        approve,
        Mock(),
        Mock(),
        Mock(),
        Mock(),
        inspect_batch=Mock(),
        delegate_batch=Mock(),
        intervene=Mock(),
        commission_next=Mock(),
        inspect_objective=Mock(),
        save_objective=Mock(),
    )
    errors: list[str] = []
    gateway.approve(SONG, "fifth", Mock(), errors.append)
    assert qt_wait(lambda: bool(errors))
    approve.assert_called_once_with(ApproveArrangementCommand(SONG, "fifth"))
    assert errors == ["Could not save."]


def test_manual_resume_joins_the_workspace_exclusion_until_the_worker_finishes(
    qt_wait: Callable[[Callable[[], bool]], bool],
) -> None:
    recovery = Mock()
    recovery.begin_manual.side_effect = [False, True]
    resume = Mock(side_effect=ValueError("Failed lookup"))
    gateway = QtArrangementGateway(
        Mock(),
        Mock(),
        Mock(),
        Mock(),
        Mock(),
        resume,
        recovery,
        inspect_batch=Mock(),
        delegate_batch=Mock(),
        intervene=Mock(),
        commission_next=Mock(),
        inspect_objective=Mock(),
        save_objective=Mock(),
    )
    errors: list[str] = []
    gateway.resume("run", "one", Mock(), errors.append)
    assert errors == ["Already recovering this request."]
    resume.assert_not_called()
    recovery.end_manual.assert_not_called()
    gateway.resume("run", "two", Mock(), errors.append)
    assert qt_wait(lambda: len(errors) == 2)
    assert errors[1] == "Failed lookup"
    recovery.begin_manual.assert_called_with(("run", "two"))
    recovery.end_manual.assert_called_once_with()


def test_objective_uses_the_displayed_generator_even_if_the_preference_changes(
    qt_wait: Callable[[Callable[[], bool]], bool],
) -> None:
    generator = GeneratorView("studio", "song", "o2")
    prior = ProductionObjectiveView(
        "earlier",
        SongPassageView("plan", "2", "edition", 4, 8),
        ArrangementRevisionView("jazz", "1"),
        GeneratorView("local", "speech", None),
        1,
        False,
    )
    inspect = Mock(return_value=ObjectiveInspectionView(generator, prior))
    save = Mock(
        return_value=replace(
            prior,
            objective_id="new",
            generator=generator,
            performances=5,
            automatic_review=True,
        )
    )
    terms = GenerationOfferView(OfferKind.FREE, 1, 0, None, confirmation="frozen")
    inspect_batch = Mock(
        side_effect=[
            BatchInspectionView(
                BatchAuthorityView("earlier", 0, 1, 0, True, ("pause",), False), terms
            ),
            BatchInspectionView(
                BatchAuthorityView("new", 0, 0, 5, False, (), False), terms
            ),
        ]
    )
    offer = Offer("free", 1, 0, None, confirmation="frozen")
    gateway = QtArrangementGateway(
        Mock(),
        Mock(),
        Mock(),
        Mock(),
        Mock(),
        Mock(),
        inspect_batch=inspect_batch,
        delegate_batch=Mock(),
        intervene=Mock(),
        commission_next=Mock(),
        inspect_objective=inspect,
        save_objective=save,
    )
    inspections: list[ObjectiveInspection] = []
    results: list[ObjectiveInspection] = []
    errors: list[str] = []
    gateway.inspect_objective(SONG, inspections.append, errors.append)
    assert qt_wait(lambda: bool(inspections))
    inspect.assert_called_once_with(InspectProductionObjectiveQuery(SONG))
    assert inspections == [
        ObjectiveInspection(
            Generator("studio", "song", "o2"),
            Batch("jazz", "1", Generator("local", "speech", None), 1, False),
            BatchOffer("earlier", 0, 1, 0, True, offer, ("pause",)),
        )
    ]
    draft = Batch("jazz", "1", inspections[0].preferred, 5, True)
    gateway.save_objective(SONG, draft, results.append, errors.append)
    assert qt_wait(lambda: bool(results))
    save.assert_called_once_with(
        SaveProductionObjectiveCommand(
            SONG,
            ArrangementRevision("jazz", "1"),
            GeneratorIdentity("studio", "song", "o2"),
            5,
            True,
        )
    )
    assert results == [
        ObjectiveInspection(
            draft.generator, draft, BatchOffer("new", 0, 0, 5, False, offer)
        )
    ]
    assert [call.args[0] for call in inspect_batch.call_args_list] == [
        InspectBatchQuery(SONG, "earlier"),
        InspectBatchQuery(SONG, "new"),
    ]
    assert not errors


def test_a_stop_reloads_the_offer_for_the_same_objective_without_submission(
    qt_wait: Callable[[Callable[[], bool]], bool],
) -> None:
    receipt = BatchAuthorityView("current", 1, 0, 4, True, (), True)
    intervene = Mock(return_value=receipt)
    terms = GenerationOfferView(
        OfferKind.INSPECTION_ONLY, 1, 0, None, "Batch stopped permanently."
    )
    inspect = Mock(return_value=BatchInspectionView(receipt, terms))
    commission = Mock()
    gateway = QtArrangementGateway(
        Mock(),
        Mock(),
        Mock(),
        Mock(),
        Mock(),
        Mock(),
        inspect_batch=inspect,
        delegate_batch=Mock(),
        intervene=intervene,
        commission_next=commission,
        inspect_objective=Mock(),
        save_objective=Mock(),
    )
    results: list[BatchOffer] = []
    errors: list[str] = []
    gateway.intervene(SONG, "current", "stop", results.append, errors.append)
    assert qt_wait(lambda: bool(results))
    intervene.assert_called_once_with(
        InterveneInBatchCommand(SONG, "current", BatchIntervention.STOP)
    )
    inspect.assert_called_once_with(InspectBatchQuery(SONG, "current"))
    assert (
        results[0].closed and results[0].offer.refusal == "Batch stopped permanently."
    )
    commission.assert_not_called()
    assert not errors
