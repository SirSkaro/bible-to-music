from collections.abc import Callable
from pathlib import Path
from unittest.mock import Mock

import pytest
from PySide6.QtWidgets import QFileDialog, QLabel, QLineEdit, QPushButton

from bible_music.app.take_review.commands import ExportWavCommand
from bible_music.app.take_review.views import (
    EvidenceSourceView,
    ExportWavView,
    ReviewOutcomeView,
    TakeReviewView,
)
from bible_music.desktop_adapter.take_review import TakeReviewWindow
from bible_music.domain.take import AudioRevisionRef

pytestmark = [pytest.mark.unit, pytest.mark.q2]


@pytest.mark.parametrize("destination", ["/exports/reviewed.wav", ""])
def test_export_uses_the_displayed_revision_when_the_producer_chooses_a_path(
    destination: str,
    qt_wait: Callable[[Callable[[], bool]], bool],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    review = TakeReviewView(
        "review",
        "take",
        "audio",
        "arrangement",
        "1",
        "Recorded listener",
        EvidenceSourceView.FULL_MIX,
        (),
        ReviewOutcomeView.MATCH,
        (),
    )
    files = Mock()
    files.find.return_value = Path("/recordings/reviewed.wav")
    export = Mock(return_value=ExportWavView("take", "audio", destination))
    choose_file = Mock(return_value=(destination, ""))
    monkeypatch.setattr(QFileDialog, "getSaveFileName", choose_file)
    window = TakeReviewWindow(Mock(), Mock(return_value=review), files, Mock(), export)
    try:
        open_review = window.findChild(QPushButton, "openSavedReview")
        export_button = window.findChild(QPushButton, "exportWav")
        assert not export_button.isEnabled()
        window.findChild(QLineEdit, "savedReviewId").setText("review")
        open_review.click()
        assert qt_wait(export_button.isEnabled)

        export_button.click()
        assert qt_wait(open_review.isEnabled)

        status = window.findChild(QLabel, "reviewStatus").text()
        choose_file.assert_called_once()
        if destination:
            export.assert_called_once_with(
                ExportWavCommand(AudioRevisionRef("take", "audio"), destination)
            )
            assert status == f"WAV exported. {destination}"
        else:
            export.assert_not_called()
            assert status == "Saved review opened."
    finally:
        window.close()
