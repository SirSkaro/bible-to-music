from collections.abc import Callable
from unittest.mock import Mock

import pytest
from PySide6.QtCore import QThread

from bible_music.app.take_review.ports.inbound import (
    BrowseTakesPort,
    ExportWavPort,
    GetAuditionAudioPort,
    GetTakePort,
    ListSavedTakeReviewsPort,
)
from bible_music.app.take_review.queries import (
    GetAuditionAudioQuery,
    GetSavedTakeReviewQuery,
)
from bible_music.app.take_review.views import (
    AuditionAudioView,
    AuditionWindowView,
    EvidenceSourceView,
    ExpectedWordView,
    FindingView,
    ObservedWordView,
    ReviewOutcomeView,
    TakeReviewView,
    TimingPrecisionView,
)
from bible_music.desktop_adapter.take_review_gateway import QtTakeReviewGateway
from bible_music.desktop_adapter.take_review_gateway_contract import (
    AuditionAudio,
    AuditionWindow,
    Finding,
    OpenedReview,
    SavedReview,
)
from bible_music.domain.take import AudioRevisionRef

pytestmark = [pytest.mark.component, pytest.mark.q2]


def test_saved_review_gateway_returns_evidence_and_exact_audio_on_the_gui_thread(
    qt_wait: Callable[[Callable[[], bool]], bool],
) -> None:
    lookup_on_gui: list[bool] = []
    completion: list[tuple[bool, OpenedReview]] = []
    failed: list[str] = []

    def get_saved(query: GetSavedTakeReviewQuery) -> TakeReviewView:
        assert query == GetSavedTakeReviewQuery("review-id")
        lookup_on_gui.append(QThread.isMainThread())
        return TakeReviewView(
            "review-id",
            "take-id",
            "repaired-audio",
            "arrangement-id",
            "arrangement-revision",
            "recorded listener",
            EvidenceSourceView.ISOLATED_VOCAL,
            (ObservedWordView("joy", 720, 820, TimingPrecisionView.PRECISE),),
            ReviewOutcomeView.LYRIC_DIFFERENCES,
            (
                FindingView(
                    (ExpectedWordView("with", 7, 1),),
                    AuditionWindowView(100, 650, TimingPrecisionView.INFERRED),
                ),
                FindingView(
                    (ExpectedWordView("peace", 10, 2),),
                    AuditionWindowView(720, 820, TimingPrecisionView.PRECISE),
                    (ObservedWordView("joy", 720, 820, TimingPrecisionView.PRECISE),),
                ),
            ),
        )

    def opened(result: OpenedReview) -> None:
        completion.append((QThread.isMainThread(), result))

    get_audio = Mock(
        spec_set=GetAuditionAudioPort,
        return_value=AuditionAudioView("take-id", "repaired-audio", b"repaired WAV"),
    )
    gateway = QtTakeReviewGateway(
        Mock(spec_set=GetTakePort),
        get_saved,
        get_audio,
        Mock(spec_set=ExportWavPort),
        browse_takes=Mock(spec_set=BrowseTakesPort),
        list_saved_reviews=Mock(spec_set=ListSavedTakeReviewsPort),
    )

    gateway.open_saved_review(
        "review-id",
        AuditionAudio("take-id", "original-audio", b"original WAV"),
        opened,
        failed.append,
    )

    assert qt_wait(lambda: bool(failed or completion))
    assert failed == []
    assert lookup_on_gui == [False]
    get_audio.assert_called_once_with(
        GetAuditionAudioQuery(AudioRevisionRef("take-id", "repaired-audio"))
    )
    on_gui, result = completion[0]
    assert on_gui
    assert result.audio.audio == AuditionAudio(
        "take-id", "repaired-audio", b"repaired WAV"
    )
    assert result.review == SavedReview(
        "review-id",
        "take-id",
        "repaired-audio",
        "arrangement-id",
        "arrangement-revision",
        "recorded listener",
        "isolated_vocal",
        "lyric_differences",
        (
            Finding(("with",), (1,), AuditionWindow(100, 650, "inferred")),
            Finding(("peace",), (2,), AuditionWindow(720, 820, "precise"), ("joy",)),
        ),
        ("joy",),
    )
