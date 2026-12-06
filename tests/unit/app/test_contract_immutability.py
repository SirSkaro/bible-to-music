from dataclasses import FrozenInstanceError

import pytest

from bible_music.app.passage_planning.queries import PreviewPassageQuery
from bible_music.app.passage_planning.views import (
    BoundaryConflictKindView,
    BoundaryConflictView,
    PassagePlanPreviewView,
    ScriptureRangeView,
    ScriptureWordView,
    SongBoundaryView,
    WordEndingView,
)
from bible_music.app.take_review.commands import (
    ImportTakeCommand,
    SaveTakeReviewCommand,
)
from bible_music.app.take_review.queries import (
    AssessTakeQuery,
    GetImportedTakeQuery,
    GetSavedTakeReviewQuery,
)
from bible_music.app.take_review.views import (
    AuditionWindowView,
    EvidenceSourceView,
    FindingView,
    ImportedTakeView,
    ObservedWordView,
    ReviewOutcomeView,
    TakeReviewView,
    TimingPrecisionView,
)
from bible_music.domain.arrangement import ArrangementRevision
from bible_music.domain.passage_plan import PermittedEnding, SongBoundaryPolicy
from bible_music.domain.take import AudioRevisionRef
from bible_music.domain.take_review import EvidenceSource, ListenerObservation

pytestmark = [pytest.mark.unit, pytest.mark.q1]

SOURCE = ScriptureRangeView("synthetic", 0, 1)
WORD = ScriptureWordView("sing", "1:1", WordEndingView.SENTENCE, True)
BOUNDARY = SongBoundaryView(1, WORD, None)
AUDIO = AudioRevisionRef("take", "audio")
OBSERVATION = ListenerObservation(AUDIO, "listener", EvidenceSource.FULL_MIX, ())
TIMING = TimingPrecisionView.INFERRED


@pytest.mark.parametrize(
    ("value", "field"),
    [
        (
            PreviewPassageQuery(
                "synthetic", "1:1", "plan", SongBoundaryPolicy(PermittedEnding.SENTENCE)
            ),
            "plan_id",
        ),
        (ScriptureRangeView("synthetic", 0, 1), "edition"),
        (WORD, "text"),
        (BOUNDARY, "position"),
        (BoundaryConflictView(BoundaryConflictKindView.PIN, 1, BOUNDARY, ()), "kind"),
        (
            PassagePlanPreviewView(SOURCE, frozenset(), (BOUNDARY,), (SOURCE,), ()),
            "source",
        ),
        (AssessTakeQuery("review", AUDIO, OBSERVATION), "audio_revision"),
        (ImportTakeCommand("take.json"), "manifest_path"),
        (GetImportedTakeQuery("take"), "take_id"),
        (ImportedTakeView("take", "audio", "arrangement", "v1"), "audio_revision"),
        (GetSavedTakeReviewQuery("review"), "review_id"),
        (
            SaveTakeReviewCommand(
                "review",
                AUDIO,
                OBSERVATION,
                ArrangementRevision("arrangement", "v1"),
                "displayed-arrangement-digest",
            ),
            "arrangement_revision",
        ),
        (AuditionWindowView(0, 10, TIMING), "start_ms"),
        (FindingView("sing", 0, 0, None), "omitted_word"),
        (ObservedWordView("sing", None, None, TIMING), "text"),
        (
            TakeReviewView(
                "review",
                "take",
                "audio",
                "arrangement",
                "v1",
                "listener",
                EvidenceSourceView.FULL_MIX,
                (),
                ReviewOutcomeView.MATCH,
                (),
            ),
            "review_id",
        ),
    ],
    ids=[
        "preview-query",
        "range-view",
        "word-view",
        "boundary-view",
        "conflict-view",
        "preview-view",
        "assess-query",
        "import-command",
        "get-imported-query",
        "imported-take-view",
        "get-saved-query",
        "save-command",
        "window-view",
        "finding-view",
        "observed-word-view",
        "review-view",
    ],
)
def test_a_caller_cannot_assign_to_a_request_or_view_field(
    value: object, field: str
) -> None:
    with pytest.raises(FrozenInstanceError):
        setattr(value, field, getattr(value, field))
