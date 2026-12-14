from dataclasses import FrozenInstanceError
from unittest.mock import create_autospec

import pytest

from bible_music.app.passage_planning.commands import DeletePassagePlanCommand
from bible_music.app.passage_planning.delete_passage_plan import (
    DeletePassagePlan,
    PreviewPassagePlanDeletion,
)
from bible_music.app.passage_planning.ports.outbound import (
    PassagePlanDeletionPreview,
    PassagePlanDeletionWriter,
)
from bible_music.app.passage_planning.queries import PreviewPassagePlanDeletionQuery
from bible_music.app.take_review.commands import DeleteTakeCommand
from bible_music.app.take_review.delete_take import DeleteTake, PreviewTakeDeletion
from bible_music.app.take_review.ports.outbound import (
    TakeDeletionPreview,
    TakeDeletionWriter,
)
from bible_music.app.take_review.queries import PreviewTakeDeletionQuery
from bible_music.app.views import (
    ArrangementRevisionView,
    DeletionImpactView,
    TakeAudioReferenceView,
)
from bible_music.domain.arrangement import ArrangementRevision
from bible_music.domain.production_deletion import DeletionImpact
from bible_music.domain.scripture import PassagePlanRevision
from bible_music.domain.take import AudioRevisionRef

pytestmark = [pytest.mark.unit, pytest.mark.q2]

PLAN_REVISION = PassagePlanRevision("source", "v3")


def test_preview_identifies_the_recordings_reviews_and_shared_arrangement() -> None:
    storage = create_autospec(TakeDeletionPreview, instance=True)
    storage.preview_take_deletion.return_value = DeletionImpact(
        ("take-to-delete",),
        (AudioRevisionRef("take-to-delete", "original"),),
        (),
        (ArrangementRevision("shared-chorus", "v2"),),
        ("blind-review",),
        ("rubric-review",),
        ("saved-finalists",),
        174,
    )

    preview = PreviewTakeDeletion(storage)(PreviewTakeDeletionQuery("take-to-delete"))

    storage.preview_take_deletion.assert_called_once_with("take-to-delete")
    assert preview == DeletionImpactView(
        ("take-to-delete",),
        (TakeAudioReferenceView("take-to-delete", "original"),),
        (),
        (ArrangementRevisionView("shared-chorus", "v2"),),
        ("blind-review",),
        ("rubric-review",),
        ("saved-finalists",),
        174,
    )


def test_confirmed_take_deletion_uses_the_selected_take_id() -> None:
    storage = create_autospec(TakeDeletionWriter, instance=True)
    storage.delete_take.return_value = DeletionImpact(
        ("take-to-delete",), (), (), (), (), (), (), 0
    )

    removed = DeleteTake(storage)(DeleteTakeCommand("take-to-delete"))

    storage.delete_take.assert_called_once_with("take-to-delete")
    assert removed.take_ids == ("take-to-delete",)


def test_passage_plan_preview_identifies_unused_arrangements_in_that_revision() -> None:
    storage = create_autospec(PassagePlanDeletionPreview, instance=True)
    storage.preview_passage_plan_deletion.return_value = DeletionImpact(
        (), (), (ArrangementRevision("unsung-chorus", "v4"),), (), (), (), (), 0
    )

    preview = PreviewPassagePlanDeletion(storage)(
        PreviewPassagePlanDeletionQuery(PLAN_REVISION)
    )

    storage.preview_passage_plan_deletion.assert_called_once_with(PLAN_REVISION)
    assert preview.removed_arrangements == (
        ArrangementRevisionView("unsung-chorus", "v4"),
    )


def test_confirmed_deletion_uses_the_exact_saved_passage_plan_revision() -> None:
    storage = create_autospec(PassagePlanDeletionWriter, instance=True)
    storage.delete_passage_plan.return_value = DeletionImpact(
        (), (), (ArrangementRevision("unsung-chorus", "v4"),), (), (), (), (), 0
    )

    removed = DeletePassagePlan(storage)(DeletePassagePlanCommand(PLAN_REVISION))

    storage.delete_passage_plan.assert_called_once_with(PLAN_REVISION)
    assert removed == DeletionImpactView(
        (), (), (ArrangementRevisionView("unsung-chorus", "v4"),), (), (), (), (), 0
    )


@pytest.mark.parametrize(
    ("snapshot", "field", "replacement"),
    (
        (PreviewTakeDeletionQuery("take"), "take_id", "another-take"),
        (DeleteTakeCommand("take"), "take_id", "another-take"),
        (
            PreviewPassagePlanDeletionQuery(PLAN_REVISION),
            "plan_revision",
            PassagePlanRevision("source", "v4"),
        ),
        (
            DeletePassagePlanCommand(PLAN_REVISION),
            "plan_revision",
            PassagePlanRevision("source", "v4"),
        ),
        (TakeAudioReferenceView("take", "original"), "revision", "repair"),
        (ArrangementRevisionView("chorus", "1"), "revision", "2"),
        (
            DeletionImpactView((), (), (), (), (), (), (), 0),
            "encoded_recording_bytes_to_remove",
            174,
        ),
    ),
)
def test_the_deletion_request_and_preview_are_immutable(
    snapshot: object, field: str, replacement: str | int | PassagePlanRevision
) -> None:
    with pytest.raises(FrozenInstanceError):
        setattr(snapshot, field, replacement)
