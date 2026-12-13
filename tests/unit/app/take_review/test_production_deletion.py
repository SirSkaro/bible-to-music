from dataclasses import FrozenInstanceError
from unittest.mock import create_autospec

import pytest

from bible_music.app.take_review.commands import DeleteProductionDataCommand
from bible_music.app.take_review.ports.outbound import (
    ProductionDeletionReader,
    ProductionDeletionWriter,
)
from bible_music.app.take_review.queries import PreviewProductionDeletionQuery
from bible_music.app.take_review.recording_storage import (
    DeleteProductionData,
    PreviewProductionDeletion,
)
from bible_music.app.take_review.views import (
    ArrangementRevisionView,
    ProductionDeletionView,
    TakeAudioReferenceView,
)
from bible_music.domain.arrangement import ArrangementRevision
from bible_music.domain.recording_storage import ProductionDeletion
from bible_music.domain.scripture import PassagePlanRevision
from bible_music.domain.take import AudioRevisionRef

pytestmark = [pytest.mark.unit, pytest.mark.q2]


def test_preview_identifies_the_recordings_reviews_and_shared_arrangement() -> None:
    storage = create_autospec(ProductionDeletionReader, instance=True)
    storage.preview_deletion.return_value = ProductionDeletion(
        ("take-to-delete",),
        (AudioRevisionRef("take-to-delete", "original"),),
        (),
        (ArrangementRevision("shared-chorus", "v2"),),
        ("blind-review",),
        ("rubric-review",),
        ("saved-finalists",),
        174,
    )

    preview = PreviewProductionDeletion(storage)(
        PreviewProductionDeletionQuery("take-to-delete")
    )

    storage.preview_deletion.assert_called_once_with("take-to-delete")
    assert preview == ProductionDeletionView(
        ("take-to-delete",),
        (TakeAudioReferenceView("take-to-delete", "original"),),
        (),
        (ArrangementRevisionView("shared-chorus", "v2"),),
        ("blind-review",),
        ("rubric-review",),
        ("saved-finalists",),
        174,
    )


def test_confirmed_deletion_uses_the_exact_saved_passage_plan_revision() -> None:
    storage = create_autospec(ProductionDeletionWriter, instance=True)
    plan = PassagePlanRevision("source", "v3")
    storage.delete_production_data.return_value = ProductionDeletion(
        (), (), (ArrangementRevision("unsung-chorus", "v4"),), (), (), (), (), 0
    )

    removed = DeleteProductionData(storage)(DeleteProductionDataCommand(plan))

    storage.delete_production_data.assert_called_once_with(plan)
    assert removed == ProductionDeletionView(
        (), (), (ArrangementRevisionView("unsung-chorus", "v4"),), (), (), (), (), 0
    )


@pytest.mark.parametrize(
    ("snapshot", "field", "replacement"),
    (
        (PreviewProductionDeletionQuery("take"), "target", "another-take"),
        (DeleteProductionDataCommand("take"), "target", "another-take"),
        (TakeAudioReferenceView("take", "original"), "revision", "repair"),
        (ArrangementRevisionView("chorus", "1"), "revision", "2"),
        (ProductionDeletionView((), (), (), (), (), (), (), 0), "recording_bytes", 174),
    ),
)
def test_the_deletion_request_and_preview_are_immutable(
    snapshot: object, field: str, replacement: str | int
) -> None:
    with pytest.raises(FrozenInstanceError):
        setattr(snapshot, field, replacement)
