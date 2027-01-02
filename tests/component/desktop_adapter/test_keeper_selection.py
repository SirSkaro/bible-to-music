from collections.abc import Callable, Iterator
from dataclasses import dataclass, replace
from unittest.mock import Mock

import pytest
from PySide6.QtCore import QCoreApplication, QEvent
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QFileDialog,
    QInputDialog,
    QLabel,
    QLineEdit,
    QListWidget,
    QMessageBox,
    QPlainTextEdit,
    QPushButton,
    QScrollArea,
    QSpinBox,
    QWidget,
)

from bible_music.app.take_review.commands import (
    ChooseKeeperCommand,
    CleanUpSongPassageCommand,
    ExportKeeperCommand,
    RecordRubricReviewCommand,
)
from bible_music.app.take_review.errors import TakeAudioUnavailable
from bible_music.app.take_review.queries import (
    GetAudioRevisionQuery,
    GetAuditionAudioQuery,
    GetFinalistsQuery,
    GetKeeperSelectionQuery,
    GetTakeQuery,
    PreviewSongPassageCleanupQuery,
)
from bible_music.app.take_review.views import (
    ArrangementView,
    AudioRevisionView,
    AuditionAudioView,
    BrowseTakesView,
    CriterionAssessmentView,
    EvidenceSourceView,
    ExportWavView,
    FinalistListView,
    FinalistView,
    KeeperSelectionView,
    ProducerRubricView,
    ReviewOutcomeView,
    RubricReviewView,
    SavedKeeperView,
    SavedTakeReviewsView,
    ScreeningView,
    SongPassageCleanupView,
    SongPassageView,
    TakeReviewView,
    TakeView,
)
from bible_music.app.views import DeletionImpactView, TakeAudioReferenceView
from bible_music.desktop_adapter.take_review import TakeReviewWindow
from bible_music.desktop_adapter.take_review_gateway import Keepers, QtTakeReviewGateway
from bible_music.desktop_adapter.take_review_gateway_contract import AudioPlayback
from bible_music.desktop_adapter.take_review_presenter import TakeReviewPresenter
from bible_music.domain.production_deletion import SongPassageRetention
from bible_music.domain.scripture import (
    PassagePlanRevision,
    ScriptureRange,
    SongPassage,
)
from bible_music.domain.take import AudioRevisionRef

pytestmark = [pytest.mark.component, pytest.mark.q2]

RUBRIC = ProducerRubricView(
    "Learn every word", "1", "Words clear and melody memorable."
)
EARLIER_RUBRIC = ProducerRubricView(
    "Clear words", "1", "Judge the clarity of each word."
)
OPEN_REVISION = AudioRevisionRef("take-one", "original")
REPAIR_REVISION = AudioRevisionRef("take-one", "repaired")
FINALIST_REVISION = AudioRevisionRef("take-two", "finalist-repair")
PASSAGE = SongPassage(PassagePlanRevision("plan", "2"), ScriptureRange("studio", 5, 15))
FIRST = RubricReviewView(
    review_id="first-judgment",
    take_id=OPEN_REVISION.take_id,
    audio_revision=OPEN_REVISION.revision,
    arrangement_id="arrangement",
    arrangement_revision="1",
    rubric=RUBRIC,
    eligible=True,
    score=93,
    reason="Clear words throughout.",
    blind_review_id=None,
    created_at="2026-12-10T14:00:00+00:00",
)
TOP = FinalistView(
    FIRST.review_id, FIRST.take_id, FIRST.audio_revision, 93, FIRST.reason
)
SECOND = FinalistView(
    review_id="second-judgment",
    take_id=FINALIST_REVISION.take_id,
    audio_revision=FINALIST_REVISION.revision,
    score=86,
    reason="The refrain is easier to sing along with.",
)
COMPARISON = FinalistListView(RUBRIC, (TOP, SECOND))
CHOICE = SavedKeeperView(COMPARISON, SECOND)
BLIND = TakeReviewView(
    "blind-lyrics",
    OPEN_REVISION.take_id,
    OPEN_REVISION.revision,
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


def _take(query: GetTakeQuery) -> TakeView:
    return TakeView(
        query.take_id,
        "original",
        "arrangement",
        "1",
        ArrangementView(()),
        SongPassageView("plan", "2", "studio", 5, 15),
        (
            AudioRevisionView("original", None, (), None),
            AudioRevisionView("repaired", "original", (800,), 2000),
        ),
    )


def _audio_revision(query: GetAudioRevisionQuery) -> TakeView:
    reference = query.audio_revision
    return replace(
        _take(GetTakeQuery(reference.take_id)), audio_revision=reference.revision
    )


def _audio(query: GetAuditionAudioQuery) -> AuditionAudioView:
    reference = query.audio_revision
    return AuditionAudioView(
        reference.take_id, reference.revision, f"WAV for {reference.revision}".encode()
    )


@dataclass(frozen=True)
class Workspace:
    window: TakeReviewWindow
    record: Mock
    compare: Mock
    get_selection: Mock
    choose: Mock
    export: Mock
    preview_cleanup: Mock
    clean_up: Mock
    get_audio: Mock
    playback: Mock
    wait: Callable[[Callable[[], bool]], bool]

    def find[Widget: QWidget](self, kind: type[Widget], name: str) -> Widget:
        widget = self.window.findChild(kind, name)
        assert widget is not None
        return widget

    def click(self, name: str, status: str) -> None:
        button = self.find(QPushButton, name)
        assert button.isEnabled(), self.status()
        button.click()
        self.wait_for(status)

    def status(self) -> str:
        return self.find(QLabel, "reviewStatus").text()

    def wait_for(self, status: str) -> None:
        assert self.wait(lambda: self.status().startswith(status)), self.status()

    def open_take(self, take_id: str = OPEN_REVISION.take_id) -> None:
        self.find(QLineEdit, "takeId").setText(take_id)
        self.click("openTake", "Take opened.")

    def open_rubric_panel(self, *, select_first: bool = True) -> None:
        self.click("showKeeperSelection", "Keeper selection opened.")
        if select_first:
            self.find(QComboBox, "savedRubrics").setCurrentIndex(1)


@pytest.fixture
def workspace(qt_wait: Callable[[Callable[[], bool]], bool]) -> Iterator[Workspace]:
    record = Mock(return_value=FIRST)
    compare = Mock(return_value=COMPARISON)
    get_selection = Mock(return_value=KeeperSelectionView((RUBRIC,), None))
    choose = Mock(return_value=CHOICE)
    export = Mock(
        return_value=ExportWavView(
            FINALIST_REVISION.take_id, FINALIST_REVISION.revision, "keeper.wav"
        )
    )
    audio = Mock(side_effect=_audio)
    playback = Mock(spec_set=AudioPlayback)
    preview_cleanup = Mock()
    clean_up = Mock()
    gateway = QtTakeReviewGateway(
        Mock(side_effect=_take),
        Mock(return_value=BLIND),
        audio,
        Mock(),
        Mock(return_value=BrowseTakesView(())),
        Mock(return_value=SavedTakeReviewsView(())),
        register_repair=Mock(),
        get_audio_revision=_audio_revision,
        deletion=Mock(),
        keepers=Keepers(
            record, choose, export, get_selection, compare, preview_cleanup, clean_up
        ),
    )
    window = TakeReviewWindow(
        TakeReviewPresenter(gateway, playback, keeper_gateway=gateway)
    )
    gateway.setParent(window)
    window.show()
    try:
        yield Workspace(
            window,
            record,
            compare,
            get_selection,
            choose,
            export,
            preview_cleanup,
            clean_up,
            audio,
            playback,
            qt_wait,
        )
    finally:
        if not window.close():
            assert qt_wait(lambda: not window.isVisible())
        window.deleteLater()
        QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)


@pytest.mark.parametrize(
    ("take_ids", "retention", "replace_shortlist", "confirmed", "status"),
    [
        (
            (),
            SongPassageRetention.KEEPER_TAKE,
            False,
            False,
            "There are no other takes to remove.",
        ),
        (
            ("take-one",),
            SongPassageRetention.KEEPER_TAKE,
            True,
            False,
            "Cleanup canceled.",
        ),
        (
            ("take-one",),
            SongPassageRetention.KEEPER_TAKE,
            True,
            True,
            "Song passage cleaned up.",
        ),
        (
            ("take-three",),
            SongPassageRetention.SAVED_FINALIST_TAKES,
            False,
            True,
            "Song passage cleaned up.",
        ),
    ],
    ids=("already-clean", "canceled", "keeper-only", "saved-finalists"),
)
def test_cleanup_previews_the_saved_choice_and_only_writes_on_confirmation(
    workspace: Workspace,
    monkeypatch: pytest.MonkeyPatch,
    take_ids: tuple[str, ...],
    retention: SongPassageRetention,
    replace_shortlist: bool,
    confirmed: bool,
    status: str,
) -> None:
    workspace.open_take()
    workspace.open_rubric_panel()
    cleanup_button = workspace.find(QPushButton, "cleanUpSongPassage")
    assert not cleanup_button.isEnabled()
    workspace.get_selection.return_value = KeeperSelectionView((RUBRIC,), CHOICE)
    workspace.click("openKeeperSelection", "Keeper selection opened.")
    assert cleanup_button.isEnabled()

    impact = DeletionImpactView(take_ids, (), (), (), (), (), (), 0)
    workspace.preview_cleanup.return_value = SongPassageCleanupView(
        "saved-list",
        TakeAudioReferenceView("take-two", "finalist-repair"),
        ("take-two",),
        impact,
        replace_shortlist,
    )
    workspace.clean_up.return_value = impact
    choose_retention = Mock(return_value=("", False))
    monkeypatch.setattr(QInputDialog, "getItem", choose_retention)
    cleanup_button.click()
    workspace.preview_cleanup.assert_not_called()
    retention_label = (
        "Keep the keeper’s take"
        if retention is SongPassageRetention.KEEPER_TAKE
        else "Keep the saved finalists’ takes"
    )
    choose_retention.return_value = (retention_label, True)
    dialog_text: list[str] = []

    def choose(dialog: QMessageBox) -> int:
        workspace.clean_up.assert_not_called()
        assert not cleanup_button.isEnabled()
        dialog_text.append(dialog.informativeText())
        button = (
            QMessageBox.StandardButton.Yes
            if confirmed
            else QMessageBox.StandardButton.Cancel
        )
        dialog.button(button).click()
        return dialog.result()

    monkeypatch.setattr(QMessageBox, "exec", choose)
    workspace.click("cleanUpSongPassage", status)

    assert choose_retention.call_args.args[3] == [
        "Keep the saved finalists’ takes",
        "Keep the keeper’s take",
    ]
    assert choose_retention.call_args.kwargs["editable"] is False
    workspace.preview_cleanup.assert_called_once_with(
        PreviewSongPassageCleanupQuery(PASSAGE, retention)
    )
    if take_ids:
        (summary,) = dialog_text
        assert "Keeper retained · take-two · finalist-repair" in summary
        assert (
            "replaced with a list containing only the keeper" in summary
        ) == replace_shortlist
    else:
        assert not dialog_text
    if confirmed:
        workspace.clean_up.assert_called_once_with(
            CleanUpSongPassageCommand(PASSAGE, retention, "saved-list")
        )
        assert not workspace.find(QPushButton, "playTake").isEnabled()
    else:
        workspace.clean_up.assert_not_called()
        assert workspace.find(QPushButton, "playTake").isEnabled()


def test_producer_records_ineligibility_with_the_open_blind_review(
    workspace: Workspace,
) -> None:
    assert not workspace.find(QPushButton, "showKeeperSelection").isEnabled()
    workspace.open_take()
    workspace.find(QLineEdit, "savedReviewId").setText(BLIND.review_id)
    workspace.click("openSavedReview", "Saved review opened.")
    workspace.open_rubric_panel()
    assert workspace.find(QLineEdit, "rubricName").text() == RUBRIC.name
    assert workspace.find(QLineEdit, "rubricRevision").text() == RUBRIC.revision
    assert (
        workspace.find(QPlainTextEdit, "rubricCriteria").toPlainText()
        == RUBRIC.criteria
    )
    eligible = workspace.find(QCheckBox, "rubricEligible")
    assert eligible.isChecked()
    eligible.setChecked(False)
    assert not workspace.find(QSpinBox, "rubricScore").isEnabled()
    workspace.find(QPlainTextEdit, "rubricReason").setPlainText(
        " A consonant is missing. "
    )
    workspace.find(QCheckBox, "fullMixAuditioned").setChecked(True)
    citation = workspace.find(QCheckBox, "citeBlindReview")
    assert citation.isVisible()
    assert not citation.isChecked()
    citation.setChecked(True)
    assert not workspace.find(QCheckBox, "repairJoinsAuditioned").isVisible()
    workspace.click("recordRubricReview", "Rubric review saved.")
    workspace.record.assert_called_once_with(
        RecordRubricReviewCommand(
            OPEN_REVISION,
            RUBRIC.name,
            RUBRIC.revision,
            RUBRIC.criteria,
            False,
            None,
            "A consonant is missing.",
            True,
            False,
            BLIND.review_id,
        )
    )


def test_opening_a_repair_requires_its_own_listening_judgment(
    workspace: Workspace,
) -> None:
    workspace.open_take()
    workspace.open_rubric_panel()
    eligible = workspace.find(QCheckBox, "rubricEligible")
    score = workspace.find(QSpinBox, "rubricScore")
    reason = workspace.find(QPlainTextEdit, "rubricReason")
    full_mix = workspace.find(QCheckBox, "fullMixAuditioned")
    joins = workspace.find(QCheckBox, "repairJoinsAuditioned")
    score.setValue(80)
    eligible.setChecked(False)
    reason.setPlainText("Old recording.")
    full_mix.setChecked(True)
    revisions = workspace.find(QComboBox, "audioRevisions")
    revisions.setCurrentIndex(revisions.findData("repaired"))
    workspace.wait_for("Take opened.")

    assert eligible.isChecked()
    assert score.value() == 0
    assert (score.minimum(), score.maximum()) == (0, 100)
    assert not reason.toPlainText()
    assert joins.isVisible()
    assert not full_mix.isChecked()
    assert not joins.isChecked()
    assert not workspace.find(QCheckBox, "citeBlindReview").isVisible()
    score.setValue(88)
    reason.setPlainText(" The repair joins are smooth. ")
    full_mix.setChecked(True)
    joins.setChecked(True)
    workspace.click("recordRubricReview", "Rubric review saved.")
    workspace.record.assert_called_once_with(
        RecordRubricReviewCommand(
            REPAIR_REVISION,
            RUBRIC.name,
            RUBRIC.revision,
            RUBRIC.criteria,
            True,
            88,
            "The repair joins are smooth.",
            True,
            True,
        )
    )


def test_producer_auditions_and_exports_the_exact_finalist_from_saved_selection(
    workspace: Workspace, monkeypatch: pytest.MonkeyPatch
) -> None:
    workspace.open_take()
    workspace.get_selection.return_value = KeeperSelectionView(
        (EARLIER_RUBRIC, RUBRIC), None
    )
    workspace.open_rubric_panel(select_first=False)
    workspace.find(QComboBox, "savedRubrics").setCurrentIndex(2)
    count = workspace.find(QSpinBox, "finalistCount")
    assert count.value() == 3
    count.setValue(0)
    assert count.value() == 1
    count.setValue(4)
    workspace.click("compareFinalists", "Finalists listed.")
    rubric_label = workspace.find(QLabel, "finalistRubric")
    assert rubric_label.text() == "Comparison · Learn every word · revision 1"
    assert workspace.find(QComboBox, "savedRubrics").currentText() == (
        "Learn every word · revision 1"
    )
    workspace.compare.assert_called_once_with(
        GetFinalistsQuery(PASSAGE, RUBRIC.name, RUBRIC.revision, 4)
    )
    assert not workspace.find(QPushButton, "chooseKeeper").isEnabled()
    rows = workspace.find(QListWidget, "finalistList")
    rows.setCurrentRow(1)
    workspace.click("auditionFinalist", "Playing finalist.")
    workspace.get_audio.assert_called_with(GetAuditionAudioQuery(FINALIST_REVISION))
    workspace.playback.play.assert_called_once_with(b"WAV for finalist-repair", None)
    workspace.click("chooseKeeper", "Keeper saved.")
    workspace.choose.assert_called_once_with(
        ChooseKeeperCommand(
            PASSAGE, FINALIST_REVISION, (FIRST.review_id, SECOND.review_id)
        )
    )
    keeper = workspace.find(QLabel, "savedKeeper")
    assert keeper.text() == "Keeper · take-two · finalist-repair · 86/100"
    assert keeper.wordWrap()

    workspace.open_take("take-in-another-song-passage")
    assert rows.count() == 0
    assert workspace.find(QComboBox, "savedRubrics").count() == 1
    assert not workspace.find(QPushButton, "exportKeeper").isEnabled()
    workspace.open_take()
    workspace.get_selection.return_value = KeeperSelectionView((RUBRIC,), CHOICE)
    workspace.click("openKeeperSelection", "Keeper selection opened.")
    assert rubric_label.text() == "Saved shortlist · Learn every word · revision 1"
    workspace.get_selection.assert_called_with(GetKeeperSelectionQuery(PASSAGE))
    assert rows.count() == 2
    assert keeper.text() == "Keeper · take-two · finalist-repair · 86/100"
    monkeypatch.setattr(
        QFileDialog, "getSaveFileName", lambda *args: ("keeper.wav", "")
    )
    workspace.click("exportKeeper", "Keeper exported.")
    workspace.export.assert_called_once_with(
        ExportKeeperCommand(PASSAGE, FINALIST_REVISION, "keeper.wav")
    )


def test_finalist_remains_visible_when_its_recording_is_unavailable(
    workspace: Workspace,
) -> None:
    workspace.open_take()
    workspace.open_rubric_panel()
    workspace.click("compareFinalists", "Finalists listed.")
    workspace.find(QListWidget, "finalistList").setCurrentRow(1)
    workspace.get_audio.side_effect = TakeAudioUnavailable("WAV unavailable.")
    workspace.click("auditionFinalist", "WAV unavailable.")
    workspace.playback.play.assert_not_called()
    assert workspace.find(QListWidget, "finalistList").count() == 2


def test_producer_can_audition_the_saved_keeper_without_selecting_a_finalist(
    workspace: Workspace,
) -> None:
    workspace.get_audio.side_effect = TakeAudioUnavailable("WAV unavailable.")
    workspace.open_take()
    workspace.open_rubric_panel()
    assert not workspace.find(QPushButton, "auditionKeeper").isEnabled()
    workspace.get_selection.return_value = KeeperSelectionView((RUBRIC,), CHOICE)
    workspace.click("openKeeperSelection", "Keeper selection opened.")
    assert not workspace.find(QPushButton, "auditionFinalist").isEnabled()
    workspace.get_audio.side_effect = _audio

    workspace.click("auditionKeeper", "Playing keeper.")

    workspace.get_audio.assert_called_with(GetAuditionAudioQuery(FINALIST_REVISION))
    workspace.playback.play.assert_called_once_with(b"WAV for finalist-repair", None)
    workspace.playback.stop.reset_mock()
    workspace.click("stopPlayback", "Playing keeper.")
    workspace.playback.stop.assert_called_once_with()


def test_producer_sees_when_a_rubric_has_no_eligible_revisions(
    workspace: Workspace,
) -> None:
    workspace.open_take()
    workspace.open_rubric_panel()
    workspace.compare.return_value = replace(COMPARISON, finalists=())
    workspace.click("compareFinalists", "No eligible revisions for this rubric.")
    assert workspace.find(QListWidget, "finalistList").count() == 0
    assert not workspace.find(QPushButton, "auditionFinalist").isEnabled()


def test_producer_can_correct_a_rubric_review_without_losing_their_judgment(
    workspace: Workspace,
) -> None:
    workspace.open_take()
    workspace.open_rubric_panel()
    workspace.record.side_effect = ValueError(
        "Use a new revision for changed criteria."
    )
    reason = workspace.find(QPlainTextEdit, "rubricReason")
    score = workspace.find(QSpinBox, "rubricScore")
    full_mix = workspace.find(QCheckBox, "fullMixAuditioned")
    reason.setPlainText("The lyrics and melody fit naturally.")
    score.setValue(82)
    full_mix.setChecked(True)

    workspace.click("recordRubricReview", "Use a new revision for changed criteria.")

    assert reason.toPlainText() == "The lyrics and melody fit naturally."
    assert score.value() == 82
    assert full_mix.isChecked()
    assert workspace.find(QPushButton, "recordRubricReview").isEnabled()


def test_changing_take_id_resets_the_judgment_only_when_the_new_take_opens(
    workspace: Workspace,
) -> None:
    workspace.open_take()
    workspace.open_rubric_panel()
    reason = workspace.find(QPlainTextEdit, "rubricReason")
    full_mix = workspace.find(QCheckBox, "fullMixAuditioned")
    reason.setPlainText("I heard this exact original.")
    full_mix.setChecked(True)

    workspace.find(QLineEdit, "takeId").setText("another-take-with-an-original")
    assert not workspace.find(QPushButton, "recordRubricReview").isEnabled()
    assert reason.toPlainText() == "I heard this exact original."
    assert full_mix.isChecked()
    workspace.click("openTake", "Take opened.")
    assert workspace.find(QComboBox, "audioRevisions").currentData() == "original"
    assert not reason.toPlainText()
    assert not full_mix.isChecked()


def test_keeper_controls_scroll_with_a_repair_open(workspace: Workspace) -> None:
    workspace.open_take()
    revisions = workspace.find(QComboBox, "audioRevisions")
    revisions.setCurrentIndex(revisions.findData("repaired"))
    workspace.wait_for("Take opened.")
    assert workspace.window.findChild(QScrollArea, "keeperControls") is None
    workspace.open_rubric_panel()
    pane = workspace.find(QScrollArea, "keeperControls")
    workspace.window.resize(
        workspace.window.width(), workspace.window.minimumSizeHint().height()
    )
    assert workspace.wait(lambda: pane.verticalScrollBar().maximum() > 0)
    assert pane.widget().width() == pane.viewport().width()
    review_button = workspace.find(QPushButton, "recordRubricReview")
    pane.ensureWidgetVisible(review_button)
    assert pane.verticalScrollBar().value() > 0
    status = workspace.find(QLabel, "reviewStatus")
    assert workspace.window.rect().contains(status.geometry())
    workspace.find(QPushButton, "showKeeperSelection").click()
    assert not pane.isVisible()
    workspace.open_rubric_panel()
    assert pane.isVisible()


def test_finalist_list_keeps_its_scroll_position_during_playback(
    workspace: Workspace,
) -> None:
    workspace.open_take()
    workspace.open_rubric_panel()
    entries = tuple(
        replace(FIRST, review_id=f"review-{index}", take_id=f"take-{index}")
        for index in range(30)
    )
    workspace.find(QSpinBox, "finalistCount").setValue(len(entries))
    workspace.compare.return_value = replace(COMPARISON, finalists=entries)
    workspace.click("compareFinalists", "Finalists listed.")
    finalists = workspace.find(QListWidget, "finalistList")
    finalists.setCurrentRow(0)
    scrollbar = finalists.verticalScrollBar()
    position = scrollbar.maximum()
    assert position > 0
    scrollbar.setValue(position)

    workspace.click("playTake", "Playing take.")

    assert scrollbar.value() == position
