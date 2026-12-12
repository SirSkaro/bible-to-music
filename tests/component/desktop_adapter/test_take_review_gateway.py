from collections.abc import Callable
from unittest.mock import Mock

import pytest
from PySide6.QtCore import QThread

from bible_music.app.take_review.commands import (
    RegisterRepairCommand,
    RegisterTakeCommand,
)
from bible_music.app.take_review.ports.inbound import (
    BrowseTakesPort,
    ExportWavPort,
    GetAuditionAudioPort,
    GetTakePort,
    ListSavedTakeReviewsPort,
    RegisterRepairPort,
    RegisterTakePort,
)
from bible_music.app.take_review.queries import (
    GetAuditionAudioQuery,
    GetSavedTakeReviewQuery,
)
from bible_music.app.take_review.views import (
    ArrangementView,
    AudioRevisionView,
    AuditionAudioView,
    AuditionWindowView,
    EvidenceSourceView,
    ExpectedWordView,
    FindingView,
    ObservedWordView,
    ReviewOutcomeView,
    TakeReviewView,
    TakeView,
    TimingPrecisionView,
)
from bible_music.desktop_adapter.take_review_gateway import QtTakeReviewGateway
from bible_music.desktop_adapter.take_review_gateway_contract import (
    AudioRevision,
    AuditionAudio,
    AuditionWindow,
    Finding,
    OpenedReview,
    OpenedTake,
    SavedReview,
)
from bible_music.domain.arrangement import ArrangementRevision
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
        joy = ObservedWordView("joy", 720, 820, TimingPrecisionView.PRECISE)
        again = ObservedWordView("again", 1000, 1300, TimingPrecisionView.PRECISE)
        return TakeReviewView(
            "review-id",
            "take-id",
            "repaired-audio",
            "arrangement-id",
            "arrangement-revision",
            "recorded listener",
            EvidenceSourceView.ISOLATED_VOCAL,
            (joy, again),
            ReviewOutcomeView.INCONCLUSIVE,
            (
                FindingView(
                    (ExpectedWordView("with", 7, 1),),
                    AuditionWindowView(100, 650, TimingPrecisionView.INFERRED),
                ),
                FindingView(
                    (ExpectedWordView("peace", 10, 2),),
                    AuditionWindowView(720, 820, TimingPrecisionView.PRECISE),
                    (joy,),
                ),
                FindingView(
                    (
                        ExpectedWordView("again", 11, 2),
                        ExpectedWordView("again", 12, 3),
                    ),
                    None,
                    (again,),
                    unresolved=True,
                    voices=("lead", "backing"),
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
        register_repair=Mock(),
        register_take=Mock(),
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
        "inconclusive",
        (
            Finding(("with",), (1,), AuditionWindow(100, 650, "inferred")),
            Finding(("peace",), (2,), AuditionWindow(720, 820, "precise"), ("joy",)),
            Finding(
                ("again", "again"),
                (2, 3),
                None,
                ("again",),
                unresolved=True,
                voices=("lead", "backing"),
            ),
        ),
        ("joy", "again"),
    )


def test_repair_gateway_opens_the_verified_child_revision(
    qt_wait: Callable[[Callable[[], bool]], bool],
) -> None:
    original = AudioRevisionView("original", None, (), None)
    repair = AudioRevisionView("repair", "original", (800, 2200), 3000)
    register = Mock(
        spec_set=RegisterRepairPort,
        return_value=TakeView(
            "take-id",
            "repair",
            "arrangement-id",
            "1",
            ArrangementView(()),
            (original, repair),
        ),
    )
    get_audio = Mock(
        spec_set=GetAuditionAudioPort,
        return_value=AuditionAudioView("take-id", "repair", b"repair WAV"),
    )
    gateway = QtTakeReviewGateway(
        Mock(spec_set=GetTakePort),
        Mock(),
        get_audio,
        Mock(spec_set=ExportWavPort),
        browse_takes=Mock(spec_set=BrowseTakesPort),
        list_saved_reviews=Mock(spec_set=ListSavedTakeReviewsPort),
        register_repair=register,
        register_take=Mock(),
    )
    opened: list[OpenedTake] = []
    failed: list[str] = []

    gateway.register_repair(
        "take-id", "original", "rendered.wav", (800, 2200), opened.append, failed.append
    )

    assert qt_wait(lambda: bool(opened or failed))
    assert failed == []
    register.assert_called_once_with(
        RegisterRepairCommand(
            AudioRevisionRef("take-id", "original"), "rendered.wav", (800, 2200)
        )
    )
    get_audio.assert_called_once_with(
        GetAuditionAudioQuery(AudioRevisionRef("take-id", "repair"))
    )
    (result,) = opened
    assert result.take.audio_revision == "repair"
    assert result.take.audio_revisions[-1] == AudioRevision(
        "repair", "original", (800, 2200), 3000
    )
    assert result.audio.audio == AuditionAudio("take-id", "repair", b"repair WAV")
    assert result.history == ()


def test_imported_take_gateway_opens_the_verified_original_revision(
    qt_wait: Callable[[Callable[[], bool]], bool],
) -> None:
    register = Mock(
        spec_set=RegisterTakePort,
        return_value=TakeView(
            "new-take", "original", "arrangement", "2", ArrangementView(())
        ),
    )
    get_audio = Mock(
        spec_set=GetAuditionAudioPort,
        return_value=AuditionAudioView("new-take", "original", b"take WAV"),
    )
    gateway = QtTakeReviewGateway(
        Mock(spec_set=GetTakePort),
        Mock(),
        get_audio,
        Mock(spec_set=ExportWavPort),
        browse_takes=Mock(spec_set=BrowseTakesPort),
        list_saved_reviews=Mock(spec_set=ListSavedTakeReviewsPort),
        register_repair=Mock(),
        register_take=register,
    )
    opened: list[OpenedTake] = []
    failed: list[str] = []

    gateway.register_take(
        "arrangement", "2", "performance.wav", opened.append, failed.append
    )

    assert qt_wait(lambda: bool(opened or failed))
    assert failed == []
    register.assert_called_once_with(
        RegisterTakeCommand(ArrangementRevision("arrangement", "2"), "performance.wav")
    )
    get_audio.assert_called_once_with(
        GetAuditionAudioQuery(AudioRevisionRef("new-take", "original"))
    )
    (result,) = opened
    assert result.audio.audio == AuditionAudio("new-take", "original", b"take WAV")
    assert result.history == ()
