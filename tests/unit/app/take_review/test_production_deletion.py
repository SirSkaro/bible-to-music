from dataclasses import FrozenInstanceError
from unittest.mock import create_autospec

import pytest

from bible_music.app.passage_planning.commands import DeletePassagePlanCommand
from bible_music.app.passage_planning.delete_passage_plan import (
    DeletePassagePlan,
    PreviewPassagePlanDeletion,
)
from bible_music.app.passage_planning.mapping.saved_passage import to_plan_deletion_view
from bible_music.app.passage_planning.ports.outbound import (
    PassagePlanDeletionPreview,
    PassagePlanDeletionWriter,
)
from bible_music.app.passage_planning.queries import PreviewPassagePlanDeletionQuery
from bible_music.app.passage_planning.views import PassagePlanDeletionView
from bible_music.app.take_review.clean_up_song_passage import (
    CleanUpSongPassage,
    PreviewSongPassageCleanup,
)
from bible_music.app.take_review.commands import (
    CleanUpSongPassageCommand,
    DeleteTakeCommand,
)
from bible_music.app.take_review.delete_take import DeleteTake, PreviewTakeDeletion
from bible_music.app.take_review.ports.outbound import (
    SongPassageCleanupPreview,
    SongPassageCleanupWriter,
    TakeDeletionPreview,
    TakeDeletionWriter,
)
from bible_music.app.take_review.queries import (
    PreviewSongPassageCleanupQuery,
    PreviewTakeDeletionQuery,
)
from bible_music.app.views import (
    ArrangementRevisionView,
    DeletionImpactView,
    TakeAudioReferenceView,
)
from bible_music.domain.arrangement import ArrangementRevision
from bible_music.domain.finalist_list import (
    FinalistEntry,
    FinalistList,
    KeeperSelection,
)
from bible_music.domain.production_deletion import (
    DeletionImpact,
    SongPassageCleanupImpact,
    SongPassageRetention,
)
from bible_music.domain.rubric_review import ProducerRubric
from bible_music.domain.scripture import (
    PassagePlanRevision,
    ScriptureRange,
    SongPassage,
)
from bible_music.domain.take import AudioRevisionRef

pytestmark = [pytest.mark.unit, pytest.mark.q2]

PLAN_REVISION = PassagePlanRevision("source", "v3")
SONG_PASSAGE = SongPassage(PLAN_REVISION, ScriptureRange("edition", 4, 8))
RETENTION = SongPassageRetention.KEEPER_TAKE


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


def test_cleanup_preview_names_the_exact_keeper_and_the_list_to_replace() -> None:
    storage = create_autospec(SongPassageCleanupPreview, instance=True)
    rubric = ProducerRubric("Learn the words", "1", "Clear lyrics.")
    keeper = FinalistEntry(
        "chosen-review",
        SONG_PASSAGE,
        AudioRevisionRef("keeper-take", "repair"),
        rubric,
        78,
        "Singable melody",
    )
    finalist = FinalistEntry(
        "other-review",
        SONG_PASSAGE,
        AudioRevisionRef("other-take", "original"),
        rubric,
        90,
        "Clear lyrics",
    )
    shortlist = FinalistList.reconstitute(
        "auditioned", SONG_PASSAGE, rubric, (finalist, keeper)
    )
    storage.preview_song_passage_cleanup.return_value = SongPassageCleanupImpact(
        KeeperSelection(shortlist, keeper),
        ("keeper-take",),
        DeletionImpact(
            ("other-take",),
            (finalist.audio_revision,),
            (),
            (),
            (),
            ("other-review",),
            ("auditioned",),
            635,
        ),
    )

    preview = PreviewSongPassageCleanup(storage)(
        PreviewSongPassageCleanupQuery(SONG_PASSAGE, RETENTION)
    )

    storage.preview_song_passage_cleanup.assert_called_once_with(
        SONG_PASSAGE, RETENTION
    )
    assert preview.saved_shortlist_id == "auditioned"
    assert preview.keeper == TakeAudioReferenceView("keeper-take", "repair")
    assert preview.retained_take_ids == ("keeper-take",)
    assert preview.replaces_saved_shortlist is True
    assert preview.deletion == DeletionImpactView(
        ("other-take",),
        (TakeAudioReferenceView("other-take", "original"),),
        (),
        (),
        (),
        ("other-review",),
        ("auditioned",),
        635,
    )


def test_confirmed_cleanup_uses_the_saved_choice_from_the_preview() -> None:
    storage = create_autospec(SongPassageCleanupWriter, instance=True)
    storage.clean_up_song_passage.return_value = DeletionImpact(
        ("other-take",), (), (), (), (), (), (), 635
    )
    command = CleanUpSongPassageCommand(SONG_PASSAGE, RETENTION, "auditioned")

    removed = CleanUpSongPassage(storage)(command)

    storage.clean_up_song_passage.assert_called_once_with(
        SONG_PASSAGE, RETENTION, "auditioned"
    )
    assert removed.take_ids == ("other-take",)
    assert removed.encoded_recording_bytes_to_remove == 635


def test_passage_plan_preview_identifies_unused_arrangements_in_that_revision() -> None:
    storage = create_autospec(PassagePlanDeletionPreview, instance=True)
    storage.preview_passage_plan_deletion.return_value = DeletionImpact(
        (), (), (ArrangementRevision("unsung-chorus", "v4"),), (), (), (), (), 0
    )

    preview = PreviewPassagePlanDeletion(storage)(
        PreviewPassagePlanDeletionQuery(PLAN_REVISION)
    )

    storage.preview_passage_plan_deletion.assert_called_once_with(PLAN_REVISION)
    assert preview.impact.removed_arrangements == (
        ArrangementRevisionView("unsung-chorus", "v4"),
    )


def test_confirmation_distinguishes_plans_and_same_size_changes_to_the_impact() -> None:
    first = DeletionImpact(("first",), (), (), (), (), (), (), 123)
    second = DeletionImpact(("second",), (), (), (), (), (), (), 123)
    other = PassagePlanRevision("another", "1")
    preview = to_plan_deletion_view(PLAN_REVISION, first)
    assert preview.impact.take_ids == ("first",)
    assert preview == to_plan_deletion_view(PLAN_REVISION, first)
    assert preview.confirmation != to_plan_deletion_view(other, first).confirmation
    assert (
        preview.confirmation
        != to_plan_deletion_view(PLAN_REVISION, second).confirmation
    )


def test_confirmed_deletion_uses_the_exact_saved_passage_plan_revision() -> None:
    storage = create_autospec(PassagePlanDeletionWriter, instance=True)
    storage.delete_passage_plan.return_value = DeletionImpact(
        (), (), (ArrangementRevision("unsung-chorus", "v4"),), (), (), (), (), 0
    )

    removed = DeletePassagePlan(storage)(
        DeletePassagePlanCommand(PLAN_REVISION, "reviewed")
    )

    storage.delete_passage_plan.assert_called_once_with(PLAN_REVISION, "reviewed")
    assert removed == DeletionImpactView(
        (), (), (ArrangementRevisionView("unsung-chorus", "v4"),), (), (), (), (), 0
    )


@pytest.mark.parametrize(
    ("snapshot", "field", "replacement"),
    (
        (PreviewTakeDeletionQuery("take"), "take_id", "another-take"),
        (DeleteTakeCommand("take"), "take_id", "another-take"),
        (
            PreviewSongPassageCleanupQuery(SONG_PASSAGE, RETENTION),
            "retention",
            SongPassageRetention.SAVED_FINALIST_TAKES,
        ),
        (
            CleanUpSongPassageCommand(SONG_PASSAGE, RETENTION, "auditioned"),
            "expected_shortlist_id",
            "later-shortlist",
        ),
        (
            PreviewPassagePlanDeletionQuery(PLAN_REVISION),
            "plan_revision",
            PassagePlanRevision("source", "v4"),
        ),
        (
            DeletePassagePlanCommand(PLAN_REVISION, "reviewed"),
            "plan_revision",
            PassagePlanRevision("source", "v4"),
        ),
        (
            PassagePlanDeletionView(
                DeletionImpactView((), (), (), (), (), (), (), 0), "reviewed"
            ),
            "confirmation",
            "replaced",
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
    snapshot: object,
    field: str,
    replacement: str | int | PassagePlanRevision | SongPassageRetention,
) -> None:
    with pytest.raises(FrozenInstanceError):
        setattr(snapshot, field, replacement)
