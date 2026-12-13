from collections.abc import Callable
from unittest.mock import Mock

import pytest
from PySide6.QtCore import QThread
from PySide6.QtWidgets import QApplication, QMessageBox, QWidget

from bible_music.app.take_review.commands import DeleteProductionDataCommand
from bible_music.app.take_review.queries import PreviewProductionDeletionQuery
from bible_music.app.take_review.views import (
    ArrangementRevisionView,
    ProductionDeletionView,
    TakeAudioReferenceView,
)
from bible_music.desktop_adapter.production_deletion import (
    ProductionDeletionActions,
    confirm_deletion,
)
from bible_music.desktop_adapter.take_review_gateway import QtTakeReviewGateway

pytestmark = [pytest.mark.component, pytest.mark.q2]


@pytest.mark.parametrize("confirmed", (False, True))
def test_take_deletion_previews_on_the_desktop_and_commits_only_after_confirmation(
    qt_app: QApplication,
    qt_wait: Callable[[Callable[[], bool]], bool],
    monkeypatch: pytest.MonkeyPatch,
    confirmed: bool,
) -> None:
    preview = Mock(
        return_value=ProductionDeletionView(
            ("a-take",),
            (TakeAudioReferenceView("a-take", "original"),),
            (ArrangementRevisionView("chorus", "2"),),
            (),
            ("review",),
            ("rubric",),
            ("finalist-list",),
            1024,
        )
    )
    delete = Mock()
    gateway = QtTakeReviewGateway(
        Mock(),
        Mock(),
        Mock(),
        Mock(),
        Mock(),
        Mock(),
        register_repair=Mock(),
        deletion=ProductionDeletionActions(preview, delete),
    )
    outcomes: list[bool] = []
    errors: list[str] = []

    def choose(dialog: QMessageBox) -> int:
        assert QThread.isMainThread()
        delete.assert_not_called()
        assert dialog.text() == "Delete take a-take?"
        assert "Arrangements removed · 1" in dialog.informativeText()
        assert "Arrangements kept · 0" in dialog.informativeText()
        assert (
            "Estimated reusable recording space · 1,024 bytes"
            in dialog.informativeText()
        )
        assert "Arrangements kept" not in dialog.detailedText()
        assert "chorus · 2" in dialog.detailedText()
        assert "a-take · original" in dialog.detailedText()
        assert "Blind review · review" in dialog.detailedText()
        assert "Rubric review · rubric" in dialog.detailedText()
        assert "finalist-list" in dialog.detailedText()
        assert dialog.defaultButton().text() == "Cancel"
        assert dialog.button(QMessageBox.StandardButton.Yes).text() == "Delete"
        button = (
            QMessageBox.StandardButton.Yes
            if confirmed
            else QMessageBox.StandardButton.Cancel
        )
        dialog.button(button).click()
        return dialog.result()

    def confirm(summary: str, details: str) -> bool:
        return confirm_deletion(parent, "Delete take a-take?", summary, details)

    parent = QWidget()
    monkeypatch.setattr(QMessageBox, "exec", choose)
    gateway.delete_take("a-take", confirm, outcomes.append, errors.append)

    assert qt_wait(lambda: bool(outcomes or errors))
    assert errors == []
    assert outcomes == [confirmed]
    preview.assert_called_once_with(PreviewProductionDeletionQuery("a-take"))
    if confirmed:
        delete.assert_called_once_with(DeleteProductionDataCommand("a-take"))
    else:
        delete.assert_not_called()
