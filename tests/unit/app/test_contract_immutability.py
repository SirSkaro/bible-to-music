from dataclasses import FrozenInstanceError

import pytest

from bible_music.app.passage_planning.commands import SavePassageCommand
from bible_music.app.passage_planning.queries import (
    ListPassagesQuery,
    PreviewPassageQuery,
    ProposeSongBoundariesQuery,
)
from bible_music.app.passage_planning.views import (
    BoundaryConflictKindView,
    BoundaryConflictView,
    ListPassagesView,
    PassagePlanPreviewView,
    SavedPassageView,
    SavedSongPassageView,
    ScriptureRangeView,
    ScriptureWordView,
    SongBoundaryView,
    VerseView,
    WordEndingView,
)
from bible_music.app.take_review.commands import (
    ChooseKeeperCommand,
    ExportKeeperCommand,
    ExportWavCommand,
    RecordRubricReviewCommand,
    RegisterRepairCommand,
    SetRecordingLimitCommand,
)
from bible_music.app.take_review.queries import (
    BrowseExistingTakesQuery,
    BrowseSongPassageTakesQuery,
    GetAudioRevisionQuery,
    GetAuditionAudioQuery,
    GetFinalistsQuery,
    GetKeeperSelectionQuery,
    GetRecordingStorageQuery,
    GetSavedTakeReviewQuery,
    GetTakeQuery,
    ListSavedTakeReviewsQuery,
)
from bible_music.app.take_review.views import (
    ArrangementPlacementView,
    ArrangementView,
    AudioRevisionView,
    AuditionAudioView,
    AuditionWindowView,
    BrowseTakesView,
    CriterionAssessmentView,
    EvidenceSourceView,
    ExpectedWordView,
    ExportWavView,
    FinalistListView,
    FinalistView,
    FindingView,
    KeeperSelectionView,
    ObservedWordView,
    PassageRecordingUsageView,
    PlacementOriginView,
    ProducerRubricView,
    RecordingStorageView,
    ReviewOutcomeView,
    RubricReviewView,
    SavedKeeperView,
    SavedTakeReviewSummaryView,
    SavedTakeReviewsView,
    ScreeningView,
    SongPassageTakesView,
    SongPassageView,
    TakeReviewView,
    TakeView,
    TimingPrecisionView,
)
from bible_music.domain.passage_plan import PermittedEnding, SongBoundaryPolicy
from bible_music.domain.scripture import (
    PassagePlanRevision,
    ScriptureRange,
    SongPassage,
)
from bible_music.domain.take import AudioRevisionRef

pytestmark = [pytest.mark.unit, pytest.mark.q1]

SOURCE = ScriptureRangeView("synthetic", 0, 1, "1:1", "Sing.")
WORD = ScriptureWordView("sing", "1:1", WordEndingView.SENTENCE, True)
VERSE = VerseView("1:1", "Sing.")
BOUNDARY = SongBoundaryView(1, WORD, None)
TIMING = TimingPrecisionView.INFERRED
ASSESSMENT = CriterionAssessmentView("Transcript", "agrees", "The words match.")
SCREENING = ScreeningView("Screening", "1", (ASSESSMENT,))
PASSAGE_VIEW = SongPassageView("plan", "v1", "synthetic", 0, 1)
PASSAGE_WITH_TAKES = SongPassageTakesView(PASSAGE_VIEW, ("take",))
PASSAGE = SongPassage(
    PassagePlanRevision("plan", "v1"), ScriptureRange("synthetic", 0, 1)
)
SUMMARY = SavedTakeReviewSummaryView(
    "review",
    "listener",
    EvidenceSourceView.FULL_MIX,
    ReviewOutcomeView.MATCH,
    "2026-01-01T12:30:00.000000+00:00",
)
AUDIO = AudioRevisionRef("take", "audio")
RUBRIC = ProducerRubricView("Memory", "1", "Prefer clear words.")
RUBRIC_REVIEW = RubricReviewView(
    "rubric-review",
    "take",
    "audio",
    "arrangement",
    "v1",
    RUBRIC,
    True,
    80,
    "Clear chorus.",
    None,
    "2026-01-01T12:30:00.000000+00:00",
)
FINALIST = FinalistView("rubric-review", "take", "audio", 80, "Clear chorus.")


@pytest.mark.parametrize(
    ("value", "field"),
    [
        (
            PreviewPassageQuery(
                "synthetic",
                "1:1",
                "1 Sing.",
                SongBoundaryPolicy(PermittedEnding.SENTENCE),
            ),
            "text",
        ),
        (
            ProposeSongBoundariesQuery(
                "synthetic",
                "1:1",
                "1 Sing.",
                SongBoundaryPolicy(PermittedEnding.SENTENCE),
            ),
            "pins",
        ),
        (SOURCE, "edition"),
        (WORD, "text"),
        (VERSE, "text"),
        (BOUNDARY, "position"),
        (BoundaryConflictView(BoundaryConflictKindView.PIN, 1, BOUNDARY, ()), "kind"),
        (
            PassagePlanPreviewView(
                SOURCE, frozenset(), (BOUNDARY,), (SOURCE,), (), (VERSE,)
            ),
            "source",
        ),
        (
            SavePassageCommand(
                "synthetic",
                "1:1",
                "1 Sing.",
                SongBoundaryPolicy(PermittedEnding.SENTENCE),
            ),
            "reference",
        ),
        (ListPassagesQuery(), "filter"),
        (ListPassagesView(()), "passages"),
        (
            SavedPassageView(
                "plan", "1", "synthetic", "1:1", "Studio translation", 0, 1, ()
            ),
            "reference",
        ),
        (SavedSongPassageView(0, 1, True, "1:1", "Sing."), "has_keeper"),
        (BrowseSongPassageTakesQuery(PASSAGE), "song_passage"),
        (BrowseExistingTakesQuery(frozenset()), "saved_song_passages"),
        (BrowseTakesView((PASSAGE_WITH_TAKES,)), "passages"),
        (PASSAGE_VIEW, "plan_revision"),
        (PASSAGE_WITH_TAKES, "take_ids"),
        (GetTakeQuery("take"), "take_id"),
        (GetAudioRevisionQuery(AUDIO), "audio_revision"),
        (
            TakeView(
                "take",
                "audio",
                "arrangement",
                "v1",
                ArrangementView(()),
                PASSAGE_VIEW,
            ),
            "audio_revision",
        ),
        (ArrangementView(()), "placements"),
        (
            ArrangementPlacementView(
                "chorus", "lead", ("sing",), PlacementOriginView.REPEAT
            ),
            "origin",
        ),
        (AudioRevisionView("repair", "original", (1000,), 3000), "join_cues_ms"),
        (GetSavedTakeReviewQuery("review"), "review_id"),
        (GetAuditionAudioQuery(AudioRevisionRef("take", "audio")), "audio_revision"),
        (AuditionAudioView("take", "audio", b"WAV"), "wav"),
        (
            ListSavedTakeReviewsQuery(AudioRevisionRef("take", "audio")),
            "audio_revision",
        ),
        (SavedTakeReviewsView((SUMMARY,)), "reviews"),
        (SUMMARY, "review_id"),
        (
            RegisterRepairCommand(AudioRevisionRef("take", "audio"), "repair.wav", ()),
            "source",
        ),
        (
            ExportWavCommand(AudioRevisionRef("take", "audio"), "copy.wav"),
            "destination",
        ),
        (ExportWavView("take", "audio", "copy.wav"), "destination"),
        (AuditionWindowView(0, 10, TIMING), "start_ms"),
        (ExpectedWordView("sing", 0, 0), "text"),
        (
            FindingView((ExpectedWordView("sing", 0, 0),), None, "Check the phrase."),
            "expected_words",
        ),
        (ASSESSMENT, "judgment"),
        (SCREENING, "assessments"),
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
                SCREENING,
            ),
            "review_id",
        ),
        (ChooseKeeperCommand(PASSAGE, AUDIO, ("rubric-review",)), "audio_revision"),
        (ExportKeeperCommand(PASSAGE, AUDIO, "keeper.wav"), "destination"),
        (
            RecordRubricReviewCommand(
                AUDIO,
                "Memory",
                "1",
                "Prefer clear words.",
                True,
                80,
                "Clear chorus.",
                True,
                False,
            ),
            "reason",
        ),
        (GetFinalistsQuery(PASSAGE, "Memory", "1"), "count"),
        (GetKeeperSelectionQuery(PASSAGE), "song_passage"),
        (RUBRIC, "criteria"),
        (RUBRIC_REVIEW, "score"),
        (FINALIST, "score"),
        (FinalistListView(RUBRIC, (FINALIST,)), "finalists"),
        (SavedKeeperView(FinalistListView(RUBRIC, (FINALIST,)), FINALIST), "keeper"),
        (KeeperSelectionView((RUBRIC,), None), "saved"),
        (GetRecordingStorageQuery(), "unused"),
        (SetRecordingLimitCommand(100), "limit_bytes"),
        (PassageRecordingUsageView("plan", "1", 25), "used_bytes"),
        (RecordingStorageView(25, 100, 75, 0, None, ()), "limit_bytes"),
    ],
    ids=[
        "preview-query",
        "propose-song-boundaries-query",
        "range-view",
        "word-view",
        "verse-view",
        "boundary-view",
        "conflict-view",
        "preview-view",
        "save-passage-command",
        "list-passages-query",
        "list-passages-view",
        "saved-passage-view",
        "saved-song-passage-view",
        "browse-query",
        "browse-exclusions-query",
        "browse-view",
        "song-passage-view",
        "song-passage-takes-view",
        "get-take-query",
        "get-audio-revision-query",
        "take-view",
        "arrangement-view",
        "placement-view",
        "audio-revision-view",
        "get-saved-query",
        "audition-audio-query",
        "audition-audio-view",
        "history-query",
        "history-view",
        "review-summary-view",
        "register-repair-command",
        "export-command",
        "export-view",
        "window-view",
        "omitted-word-view",
        "finding-view",
        "criterion-assessment-view",
        "screening-view",
        "observed-word-view",
        "review-view",
        "choose-keeper-command",
        "export-keeper-command",
        "record-rubric-review-command",
        "finalists-query",
        "keeper-selection-query",
        "producer-rubric-view",
        "rubric-review-view",
        "finalist-view",
        "finalist-list-view",
        "saved-keeper-view",
        "keeper-selection-view",
        "get-recording-storage-query",
        "set-recording-limit-command",
        "passage-recording-usage-view",
        "recording-storage-view",
    ],
)
def test_a_caller_cannot_modify_a_request_or_view(value: object, field: str) -> None:
    with pytest.raises(FrozenInstanceError):
        setattr(value, field, getattr(value, field, None))
