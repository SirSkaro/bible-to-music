from collections.abc import Callable, Iterator
from dataclasses import replace
from unittest.mock import Mock

import pytest
from PySide6.QtWidgets import QFileDialog, QLabel, QLineEdit, QPushButton

from bible_music.app.take_review.commands import ExportWavCommand
from bible_music.app.take_review.ports.inbound import (
    ExportWavPort,
    GetAuditionAudioPort,
    GetSavedTakeReviewPort,
)
from bible_music.app.take_review.queries import (
    GetAuditionAudioQuery,
    GetSavedTakeReviewQuery,
)
from bible_music.app.take_review.views import (
    AuditionAudioView,
    CriterionAssessmentView,
    EvidenceSourceView,
    ExportWavView,
    ReviewOutcomeView,
    ScreeningView,
    TakeReviewView,
)
from bible_music.desktop_adapter.take_review import TakeReviewWindow
from bible_music.desktop_adapter.take_review_gateway import QtTakeReviewGateway
from bible_music.desktop_adapter.take_review_presenter import TakeReviewPresenter
from bible_music.domain.take import AudioRevisionRef

pytestmark = [pytest.mark.unit, pytest.mark.q2]


@pytest.fixture
def exporter() -> Mock:
    return Mock(spec_set=ExportWavPort)


@pytest.fixture
def review_window(exporter: Mock) -> Iterator[TakeReviewWindow]:
    original = TakeReviewView(
        "original-review",
        "take",
        "original-audio",
        "arrangement",
        "1",
        "Recorded listener",
        EvidenceSourceView.FULL_MIX,
        (),
        ReviewOutcomeView.MATCH,
        (),
        ScreeningView(
            "Words",
            "1",
            (CriterionAssessmentView("Transcript", "agrees", "The words match."),),
        ),
    )
    revised = replace(
        original, review_id="revised-review", audio_revision="revised-audio"
    )
    reviews = {
        GetSavedTakeReviewQuery(review.review_id): review
        for review in (original, revised)
    }
    get_saved = Mock(spec_set=GetSavedTakeReviewPort, side_effect=reviews.__getitem__)

    def get_audio(query: GetAuditionAudioQuery) -> AuditionAudioView:
        revision = query.audio_revision
        return AuditionAudioView(
            revision.take_id, revision.revision, b"verified WAV bytes"
        )

    gateway = QtTakeReviewGateway(
        Mock(),
        get_saved,
        Mock(spec_set=GetAuditionAudioPort, side_effect=get_audio),
        exporter,
        browse_takes=Mock(),
        list_saved_reviews=Mock(),
        register_repair=Mock(),
        get_audio_revision=Mock(),
        deletion=Mock(),
    )
    window = TakeReviewWindow(
        TakeReviewPresenter(gateway, Mock(), keeper_gateway=gateway)
    )
    try:
        yield window
    finally:
        window.close()


def _open_review(
    window: TakeReviewWindow,
    review_id: str,
    qt_wait: Callable[[Callable[[], bool]], bool],
) -> None:
    open_review = window.findChild(QPushButton, "openSavedReview")
    window.findChild(QLineEdit, "savedReviewId").setText(review_id)
    open_review.click()
    assert qt_wait(open_review.isEnabled)


def _choose_export_destination(
    window: TakeReviewWindow,
    destination: str,
    qt_wait: Callable[[Callable[[], bool]], bool],
    monkeypatch: pytest.MonkeyPatch,
) -> str:
    choose_file = Mock(return_value=(destination, ""))
    monkeypatch.setattr(QFileDialog, "getSaveFileName", choose_file)
    window.findChild(QPushButton, "exportWav").click()
    assert qt_wait(window.findChild(QPushButton, "openSavedReview").isEnabled)
    choose_file.assert_called_once()
    return window.findChild(QLabel, "reviewStatus").text()


def test_export_follows_the_displayed_review_when_the_producer_switches_reviews(
    review_window: TakeReviewWindow,
    exporter: Mock,
    qt_wait: Callable[[Callable[[], bool]], bool],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    assert not review_window.findChild(QPushButton, "exportWav").isEnabled()
    _open_review(review_window, "original-review", qt_wait)
    _open_review(review_window, "revised-review", qt_wait)
    destination = "/exports/reviewed.wav"
    exporter.return_value = ExportWavView("take", "revised-audio", destination)

    status = _choose_export_destination(
        review_window, destination, qt_wait, monkeypatch
    )

    exporter.assert_called_once_with(
        ExportWavCommand(AudioRevisionRef("take", "revised-audio"), destination)
    )
    assert status == f"WAV exported. {destination}"
    assert review_window.close()


def test_cancelling_export_leaves_the_review_open(
    review_window: TakeReviewWindow,
    exporter: Mock,
    qt_wait: Callable[[Callable[[], bool]], bool],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _open_review(review_window, "original-review", qt_wait)

    status = _choose_export_destination(review_window, "", qt_wait, monkeypatch)

    exporter.assert_not_called()
    assert status == "Saved review opened."
