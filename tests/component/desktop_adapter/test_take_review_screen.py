from collections.abc import Callable, Iterator
from dataclasses import dataclass, replace
from threading import Event
from unittest.mock import Mock, call

import pytest
from PySide6.QtCore import (
    QCoreApplication,
    QEvent,
    QPersistentModelIndex,
    Qt,
    QThread,
    QTimer,
)
from PySide6.QtGui import QTextCursor
from PySide6.QtWidgets import (
    QApplication,
    QComboBox,
    QFileDialog,
    QLabel,
    QLineEdit,
    QListWidget,
    QPlainTextEdit,
    QPushButton,
    QTreeWidget,
)
from reactivex.subject import BehaviorSubject

from bible_music.app.take_review.commands import ListenToTakeCommand
from bible_music.app.take_review.errors import (
    TakeAudioUnavailable,
    TakeReviewStorageError,
)
from bible_music.app.take_review.ports.inbound import (
    ExportWavPort,
    GetAuditionAudioPort,
    GetSavedTakeReviewPort,
    GetTakePort,
    ListenToTakePort,
    ListSavedTakeReviewsPort,
)
from bible_music.app.take_review.queries import (
    GetAuditionAudioQuery,
    GetSavedTakeReviewQuery,
    GetTakeQuery,
    ListSavedTakeReviewsQuery,
)
from bible_music.app.take_review.views import (
    ArrangementPlacementView,
    ArrangementView,
    AuditionAudioView,
    AuditionWindowView,
    BrowseTakesView,
    CriterionAssessmentView,
    EvidenceSourceView,
    ExpectedWordView,
    FindingView,
    PlacementOriginView,
    ReviewOutcomeView,
    SavedTakeReviewSummaryView,
    SavedTakeReviewsView,
    ScreeningView,
    SongPassageTakesView,
    SongPassageView,
    TakeReviewView,
    TakeView,
    TimingPrecisionView,
)
from bible_music.desktop_adapter.take_review import TakeReviewWindow
from bible_music.desktop_adapter.take_review_gateway import QtTakeReviewGateway
from bible_music.desktop_adapter.take_review_gateway_contract import (
    AudioPlayback,
    AuditionWindow,
)
from bible_music.desktop_adapter.take_review_presenter import (
    AudioRevisionRow,
    KeeperPaneVm,
    ReviewRow,
    SongPassageRow,
    TakeReviewPresenter,
    TakeReviewVm,
)
from bible_music.domain.take import AudioRevisionRef

pytestmark = [pytest.mark.component, pytest.mark.q2]
WAV = b"verified WAV bytes"
WINDOW = AuditionWindow(220, 1100, "inferred")
REVISION = AudioRevisionRef("take-id", "audio-revision")
REVIEW = TakeReviewView(
    "review-id",
    REVISION.take_id,
    REVISION.revision,
    "arrangement-id",
    "arrangement-revision",
    "listener",
    EvidenceSourceView.FULL_MIX,
    (),
    ReviewOutcomeView.OMISSION,
    (
        FindingView(
            (ExpectedWordView("with", 12, 3),),
            AuditionWindowView(220, 1100, TimingPrecisionView.INFERRED),
            "Check the phrase.",
        ),
    ),
    ScreeningView(
        "Words",
        "1",
        (CriterionAssessmentView("Transcript", "differs", "A word is missing."),),
    ),
)
TAKE = TakeView(
    REVIEW.take_id,
    REVIEW.audio_revision,
    REVIEW.arrangement_id,
    REVIEW.arrangement_revision,
    ArrangementView(
        (
            ArrangementPlacementView(
                "Verse", "lead", ("with", "joy"), PlacementOriginView.FIRST_USE
            ),
        )
    ),
    SongPassageView("plan", "v1", "studio", 0, 2),
)
SAVED_SUMMARY = SavedTakeReviewSummaryView(
    "earlier-review",
    "Earlier listener",
    EvidenceSourceView.FULL_MIX,
    ReviewOutcomeView.MATCH,
    created_at="2026-12-09T14:15:16.000000+00:00",
)


def _audition_audio(query: GetAuditionAudioQuery) -> AuditionAudioView:
    revision = query.audio_revision
    return AuditionAudioView(revision.take_id, revision.revision, WAV)


@dataclass(frozen=True)
class Screen:
    window: TakeReviewWindow
    browse_takes: Mock
    get_take: Mock
    get_saved: Mock
    list_saved_reviews: Mock
    listen: Mock
    get_audio: Mock
    playback: Mock
    wait_until: Callable[[Callable[[], bool]], bool]

    def button(self, name: str) -> QPushButton:
        return self.window.findChild(QPushButton, name)

    def saved_id(self) -> QLineEdit:
        return self.window.findChild(QLineEdit, "savedReviewId")

    def take_id(self) -> QLineEdit:
        return self.window.findChild(QLineEdit, "takeId")

    def evidence(self) -> QPlainTextEdit:
        return self.window.findChild(QPlainTextEdit, "reviewEvidence")

    def arrangement(self) -> QPlainTextEdit:
        return self.window.findChild(QPlainTextEdit, "takeArrangement")

    def catalog(self) -> QTreeWidget:
        return self.window.findChild(QTreeWidget, "takeBrowser")

    def history(self) -> QListWidget:
        return self.window.findChild(QListWidget, "reviewHistory")

    def history_hint(self) -> QLabel:
        return self.window.findChild(QLabel, "reviewHistoryHint")

    def history_ids(self) -> list[str]:
        history = self.history()
        return [
            history.item(row).data(Qt.ItemDataRole.UserRole)
            for row in range(history.count())
        ]

    def status(self) -> str:
        return self.window.findChild(QLabel, "reviewStatus").text()

    def wait_for_status(self, message: str) -> None:
        assert self.wait_until(lambda: self.status().startswith(message)), self.status()

    def click_and_wait(self, button: str, message: str) -> None:
        self.button(button).click()
        self.wait_for_status(message)

    def open_saved_review(self) -> None:
        self.saved_id().setText(REVIEW.review_id)
        self.click_and_wait("openSavedReview", "Saved review opened.")


@pytest.fixture
def screen(qt_wait: Callable[[Callable[[], bool]], bool]) -> Iterator[Screen]:
    browse_takes = Mock(return_value=BrowseTakesView(()))
    get_take = Mock(spec_set=GetTakePort, return_value=TAKE)
    get_saved = Mock(spec_set=GetSavedTakeReviewPort, return_value=REVIEW)
    list_saved_reviews = Mock(
        spec_set=ListSavedTakeReviewsPort,
        return_value=SavedTakeReviewsView((SAVED_SUMMARY,)),
    )
    listen = Mock(spec_set=ListenToTakePort, return_value=REVIEW)
    get_audio = Mock(spec_set=GetAuditionAudioPort, side_effect=_audition_audio)
    playback = Mock(spec_set=AudioPlayback)
    gateway = QtTakeReviewGateway(
        get_take,
        get_saved,
        get_audio,
        Mock(spec_set=ExportWavPort),
        browse_takes=browse_takes,
        list_saved_reviews=list_saved_reviews,
        listen_to_take=listen,
        register_repair=Mock(),
        get_audio_revision=Mock(),
        deletion=Mock(),
    )
    window = TakeReviewWindow(
        TakeReviewPresenter(gateway, playback, keeper_gateway=gateway)
    )
    gateway.setParent(window)
    try:
        yield Screen(
            window,
            browse_takes,
            get_take,
            get_saved,
            list_saved_reviews,
            listen,
            get_audio,
            playback,
            qt_wait,
        )
    finally:
        if not window.close():
            assert qt_wait(lambda: not window.isVisible())
        window.deleteLater()
        QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)


@pytest.fixture
def open_take(screen: Screen) -> Screen:
    screen.take_id().setText(TAKE.take_id)
    screen.click_and_wait("openTake", "Take opened.")
    return screen


def test_window_stays_subscribed_when_closure_is_deferred(qt_app: QApplication) -> None:
    initial = _initial_view()
    views = BehaviorSubject(initial)
    presenter = _window_presenter(views)
    presenter.request_close.return_value = False
    window = TakeReviewWindow(presenter)
    status = window.findChild(QLabel, "reviewStatus")
    window.show()
    try:
        assert not window.close()
        views.on_next(replace(initial, status="Still listening."))
        assert window.isVisible()
        assert status.text() == "Still listening."
    finally:
        presenter.request_close.return_value = True
        window.close()


def test_the_workspace_opens_registered_takes_and_saved_reviews(screen: Screen) -> None:
    assert screen.button("openTake").isEnabled()
    assert screen.button("openSavedReview").isEnabled()
    for action in (
        "openReplay",
        "assessReplay",
        "listenToTake",
        "importTake",
        "saveReview",
        "locateWav",
    ):
        assert screen.window.findChild(QPushButton, action) is None


def test_the_producer_opens_a_registered_take_from_its_song_passage(
    screen: Screen,
) -> None:
    screen.click_and_wait("browseTakes", "No registered takes.")
    screen.browse_takes.return_value = BrowseTakesView(
        (
            SongPassageTakesView(
                SongPassageView("plan", "2", "edition", 9, 16), (TAKE.take_id,)
            ),
        )
    )
    screen.list_saved_reviews.return_value = SavedTakeReviewsView(())
    screen.window.restrict_to_catalog()
    assert screen.take_id().isHidden()
    assert screen.saved_id().isHidden()
    assert screen.button("openTake").isHidden()
    assert screen.button("openSavedReview").isHidden()
    screen.window.browse()
    screen.wait_for_status("Takes listed.")

    group = screen.catalog().topLevelItem(0)
    label = "edition · words 10–16 · plan (revision 2)"
    assert group.text(0) == label
    assert group.toolTip(0) == label
    assert group.isExpanded()
    screen.catalog().setCurrentItem(group)
    assert not screen.button("openBrowsedTake").isEnabled()

    take_item = group.child(0)
    assert take_item.toolTip(0) == TAKE.take_id
    screen.catalog().setCurrentItem(take_item)
    assert screen.button("openBrowsedTake").isEnabled()
    screen.click_and_wait("openBrowsedTake", "Take opened.")
    assert screen.button("registerRepair").isEnabled()
    assert screen.window.findChild(QPushButton, "registerTake") is None

    assert screen.take_id().text() == TAKE.take_id
    assert screen.arrangement().toPlainText() == "Verse · lead: with joy"
    assert screen.arrangement().isReadOnly()
    assert screen.history_hint().text() == "No saved reviews for this audio revision."
    assert not screen.history_hint().isHidden()
    assert not screen.button("openHistoryReview").isEnabled()
    screen.listen.assert_not_called()

    screen.browse_takes.return_value = BrowseTakesView(())
    screen.click_and_wait("browseTakes", "No registered takes.")
    assert screen.catalog().topLevelItemCount() == 0


def test_producer_can_play_the_opened_take_before_reviewing(open_take: Screen) -> None:
    open_take.click_and_wait("playTake", "Playing take.")

    open_take.playback.play.assert_called_once_with(WAV, None)
    open_take.listen.assert_not_called()
    assert not open_take.button("exportWav").isEnabled()


def test_producer_reviews_and_auditions_the_exact_revision_from_history(
    open_take: Screen,
) -> None:
    saved = SavedTakeReviewSummaryView(
        REVIEW.review_id,
        REVIEW.listener,
        REVIEW.evidence_source,
        REVIEW.outcome,
        created_at="2026-12-10T14:15:16.012345+00:00",
    )

    def save_review(command: ListenToTakeCommand) -> TakeReviewView:
        open_take.list_saved_reviews.return_value = SavedTakeReviewsView(
            (saved, SAVED_SUMMARY)
        )
        return REVIEW

    open_take.listen.side_effect = save_review
    open_take.click_and_wait("reviewSelectedTake", "Review saved.")
    assert open_take.history_ids() == ["review-id", "earlier-review"]
    assert open_take.history().item(0).text().startswith("2026-12-10 14:15:16 UTC · ")
    open_take.history().setCurrentRow(0)
    assert open_take.button("openHistoryReview").isEnabled()
    open_take.click_and_wait("openHistoryReview", "Saved review opened.")
    open_take.click_and_wait("playFinding", "Playing audition window.")

    open_take.listen.assert_called_once_with(ListenToTakeCommand(REVISION))
    assert open_take.list_saved_reviews.call_args_list == [
        call(ListSavedTakeReviewsQuery(REVISION)),
        call(ListSavedTakeReviewsQuery(REVISION)),
    ]
    open_take.get_saved.assert_called_once_with(GetSavedTakeReviewQuery("review-id"))
    open_take.get_audio.assert_called_once_with(GetAuditionAudioQuery(REVISION))
    open_take.playback.play.assert_called_once_with(WAV, WINDOW)
    assert open_take.button("reviewSelectedTake").isEnabled()
    evidence = open_take.evidence().toPlainText()
    assert "Arrangement placement: 4" in evidence.splitlines()
    assert evidence.index("220–1100 ms (inferred)") < evidence.index("Audio revision:")
    assert open_take.evidence().isReadOnly()


def test_history_refresh_failure_keeps_the_saved_review_and_the_previous_history(
    open_take: Screen,
) -> None:
    open_take.list_saved_reviews.side_effect = TakeReviewStorageError(
        "Could not read saved reviews."
    )

    open_take.click_and_wait("reviewSelectedTake", "Review saved.")

    assert open_take.status() == "Review saved. Could not refresh saved reviews."
    assert open_take.history_ids() == ["earlier-review"]
    assert open_take.saved_id().text() == "review-id"
    assert "Missing word: with" in open_take.evidence().toPlainText()
    open_take.click_and_wait("playFinding", "Playing audition window.")
    open_take.playback.play.assert_called_once_with(WAV, WINDOW)


def test_opening_a_take_leaves_reviewing_an_explicit_action(screen: Screen) -> None:
    take_id = " take-id "
    screen.get_take.return_value = replace(TAKE, take_id=take_id)
    screen.open_saved_review()
    screen.get_saved.reset_mock()
    screen.get_audio.reset_mock()
    screen.take_id().setText(take_id)

    screen.click_and_wait("openTake", "Take opened.")

    screen.get_take.assert_called_once_with(GetTakeQuery(take_id))
    screen.list_saved_reviews.assert_called_once_with(
        ListSavedTakeReviewsQuery(AudioRevisionRef(take_id, "audio-revision"))
    )
    assert screen.history_ids() == ["earlier-review"]
    assert (
        screen.history()
        .item(0)
        .text()
        .startswith(
            "2026-12-09 14:15:16 UTC · Matches arrangement · Earlier listener · full mix"
        )
    )
    assert "Earlier listener" in screen.history().item(0).toolTip()
    assert screen.history_hint().isHidden()
    screen.get_saved.assert_not_called()
    screen.get_audio.assert_called_once_with(
        GetAuditionAudioQuery(AudioRevisionRef(take_id, "audio-revision"))
    )
    screen.listen.assert_not_called()
    assert screen.evidence().toPlainText().splitlines() == [
        f"Take: {take_id}",
        "Audio revision: audio-revision",
        "Arrangement: arrangement-id (revision arrangement-revision)",
    ]
    assert screen.button("reviewSelectedTake").isEnabled()
    assert screen.button("playTake").isEnabled()
    assert not screen.button("playFinding").isEnabled()


@pytest.mark.parametrize(
    ("reviewed_take", "can_review_selected"),
    [
        pytest.param(TAKE, True, id="same-revisions"),
        pytest.param(replace(TAKE, take_id="another-take"), False, id="different-take"),
        pytest.param(
            replace(TAKE, audio_revision="other-audio"), False, id="different-audio"
        ),
        pytest.param(
            replace(TAKE, arrangement_revision="1"),
            False,
            id="different-arrangement-revision",
        ),
        pytest.param(
            replace(TAKE, arrangement_id="another-arrangement"),
            False,
            id="different-arrangement",
        ),
    ],
)
def test_a_saved_review_keeps_the_selection_only_for_its_exact_revisions(
    open_take: Screen, reviewed_take: TakeView, can_review_selected: bool
) -> None:
    different_wav = b"a different verified WAV"
    audio_ref = AudioRevisionRef(reviewed_take.take_id, reviewed_take.audio_revision)
    open_take.get_audio.reset_mock()
    open_take.get_audio.side_effect = None
    open_take.get_audio.return_value = AuditionAudioView(
        audio_ref.take_id, audio_ref.revision, different_wav
    )
    open_take.get_saved.return_value = replace(
        REVIEW,
        take_id=reviewed_take.take_id,
        audio_revision=reviewed_take.audio_revision,
        arrangement_id=reviewed_take.arrangement_id,
        arrangement_revision=reviewed_take.arrangement_revision,
    )

    open_take.open_saved_review()

    if audio_ref == REVISION:
        open_take.get_audio.assert_not_called()
    else:
        open_take.get_audio.assert_called_once_with(GetAuditionAudioQuery(audio_ref))
    assert open_take.button("reviewSelectedTake").isEnabled() == can_review_selected
    assert open_take.history_ids() == (
        ["earlier-review"] if can_review_selected else []
    )
    assert open_take.history_hint().isHidden() == can_review_selected
    if not can_review_selected:
        assert (
            open_take.history_hint().text() == "Open a take to see its saved reviews."
        )
    assert open_take.arrangement().toPlainText() == (
        "Verse · lead: with joy" if can_review_selected else ""
    )
    assert open_take.button("playFinding").isEnabled()
    open_take.click_and_wait("playFinding", "Playing audition window.")
    open_take.playback.play.assert_called_once_with(
        WAV if audio_ref == REVISION else different_wav, WINDOW
    )
    open_take.listen.assert_not_called()


def test_producer_can_play_full_take_even_with_an_audition_window(
    screen: Screen,
) -> None:
    lookup_threads: list[bool] = []
    playback_threads: list[bool] = []

    def load_audio(query: GetAuditionAudioQuery) -> AuditionAudioView:
        lookup_threads.append(QThread.isMainThread())
        return _audition_audio(query)

    def play_wav(wav: bytes, window: AuditionWindow | None) -> None:
        playback_threads.append(QThread.isMainThread())

    screen.get_audio.side_effect = load_audio
    screen.playback.play.side_effect = play_wav
    screen.open_saved_review()
    screen.click_and_wait("playTake", "Playing take.")

    screen.playback.play.assert_called_once_with(WAV, None)
    assert lookup_threads and not any(lookup_threads)
    assert playback_threads == [True]


def test_producer_plays_and_stops_the_whole_take_without_finding_timing(
    screen: Screen,
) -> None:
    screen.get_saved.return_value = replace(
        REVIEW,
        findings=(
            FindingView((ExpectedWordView("with", 12, 0),), None, "Check the phrase."),
        ),
    )
    assert not screen.button("playTake").isEnabled()
    assert not screen.button("stopPlayback").isEnabled()

    screen.open_saved_review()
    screen.click_and_wait("playTake", "Playing take.")
    screen.playback.stop.reset_mock()
    screen.button("stopPlayback").click()

    screen.playback.play.assert_called_once_with(WAV, None)
    screen.playback.stop.assert_called_once_with()
    assert not screen.button("playFinding").isEnabled()
    assert "timing unavailable" in screen.evidence().toPlainText()


def test_producer_can_read_the_transcript_assessment_beside_the_finding(
    screen: Screen,
) -> None:
    screen.window.resize(1024, 680)
    screen.window.show()
    screen.open_saved_review()

    evidence = screen.evidence()
    findings = screen.window.findChild(QListWidget, "reviewFindings")
    assert findings.isVisible() and findings.currentRow() == 0
    assessment = evidence.document().find("Transcript · Differs")
    assert not assessment.isNull()
    assert evidence.viewport().rect().contains(evidence.cursorRect(assessment))
    assert evidence.width() > findings.width()


def test_producer_can_audition_a_saved_review_with_its_wav(screen: Screen) -> None:
    screen.saved_id().setText(" review-id ")
    screen.click_and_wait("openSavedReview", "Saved review opened.")
    assert screen.status() == "Saved review opened."
    screen.click_and_wait("playFinding", "Playing audition window.")

    screen.get_saved.assert_called_once_with(GetSavedTakeReviewQuery("review-id"))
    screen.playback.play.assert_called_once_with(WAV, WINDOW)


def test_producer_auditions_the_selected_omission(screen: Screen) -> None:
    screen.get_saved.return_value = replace(
        REVIEW,
        findings=(
            *REVIEW.findings,
            FindingView(
                (
                    ExpectedWordView("today", 16, 4),
                    ExpectedWordView("and", 17, 4),
                    ExpectedWordView("forever", 18, 5),
                ),
                AuditionWindowView(1400, 1800, TimingPrecisionView.INFERRED),
                "Check the line.",
            ),
            FindingView((ExpectedWordView("again", 19, 5),), None, "Check the repeat."),
        ),
    )
    screen.open_saved_review()
    findings = screen.window.findChild(QListWidget, "reviewFindings")

    assert findings.currentRow() == 0
    screen.click_and_wait("playFinding", "Playing audition window.")
    screen.playback.play.assert_called_once_with(WAV, WINDOW)

    findings.setCurrentRow(1)
    assert findings.item(1).text() == "today and forever · placements 5, 6"
    assert "Missing phrase: today and forever" in screen.evidence().toPlainText()
    screen.playback.play.reset_mock()
    screen.click_and_wait("playFinding", "Playing audition window.")
    screen.playback.play.assert_called_once_with(
        WAV, AuditionWindow(1400, 1800, "inferred")
    )

    findings.setCurrentRow(2)
    assert findings.item(2).text() == "again · placement 6"
    assert "timing unavailable" in screen.evidence().toPlainText()
    assert not screen.button("playFinding").isEnabled()
    assert screen.button("playTake").isEnabled()

    screen.open_saved_review()
    assert findings.currentRow() == 0


def test_review_allows_the_window_to_process_events_while_sqlite_is_waiting(
    open_take: Screen,
) -> None:
    entered = Event()
    release = Event()
    on_main_thread: list[bool] = []

    def listen_and_save(command: ListenToTakeCommand) -> TakeReviewView:
        on_main_thread.append(QThread.isMainThread())
        entered.set()
        if not release.wait(timeout=1):
            raise ValueError("The event loop could not release the writer.")
        return REVIEW

    open_take.listen.side_effect = listen_and_save
    open_take.history().setCurrentRow(0)
    assert open_take.button("openHistoryReview").isEnabled()
    try:
        open_take.button("reviewSelectedTake").click()
        assert entered.wait(timeout=1)
        assert open_take.status() == "Listening to take…"
        for action in (
            "browseTakes",
            "openBrowsedTake",
            "openHistoryReview",
            "openTake",
            "reviewSelectedTake",
            "openSavedReview",
            "playTake",
            "playFinding",
            "stopPlayback",
        ):
            assert not open_take.button(action).isEnabled(), action
        assert not open_take.take_id().isEnabled()
        assert not open_take.saved_id().isEnabled()
        QTimer.singleShot(0, release.set)
        open_take.wait_for_status("Review saved.")
    finally:
        release.set()

    assert on_main_thread == [False]
    assert open_take.button("reviewSelectedTake").isEnabled()


def test_closing_the_window_lets_a_pending_review_finish(open_take: Screen) -> None:
    open_take.window.show()
    release = Event()
    saved = Event()

    def finish_review(command: ListenToTakeCommand) -> TakeReviewView:
        if not release.wait(timeout=2):
            raise TimeoutError("The test did not release the review.")
        saved.set()
        return REVIEW

    open_take.listen.side_effect = finish_review
    open_take.button("reviewSelectedTake").click()
    try:
        assert not open_take.window.close()
        assert open_take.window.isVisible()
        assert open_take.status().startswith("Finishing the current operation")
    finally:
        release.set()

    assert open_take.wait_until(lambda: not open_take.window.isVisible())
    assert saved.is_set()


def test_a_failed_review_leaves_the_window_open_when_closing(open_take: Screen) -> None:
    open_take.window.show()
    evidence = open_take.evidence().toPlainText()
    release = Event()

    def fail_save(command: ListenToTakeCommand) -> TakeReviewView:
        if not release.wait(timeout=2):
            raise TimeoutError("The test did not release the review.")
        raise TakeReviewStorageError("Could not save this review.")

    open_take.listen.side_effect = fail_save
    open_take.button("reviewSelectedTake").click()
    try:
        assert not open_take.window.close()
    finally:
        release.set()

    open_take.wait_for_status("Could not save this review.")
    assert open_take.window.isVisible()
    assert open_take.button("reviewSelectedTake").isEnabled()
    assert open_take.evidence().toPlainText() == evidence


def test_unexpected_operation_failure_returns_control_to_the_producer(
    screen: Screen,
    caplog: pytest.LogCaptureFixture,
) -> None:
    screen.get_saved.side_effect = RuntimeError("unexpected failure")
    screen.saved_id().setText("review-id")

    screen.click_and_wait("openSavedReview", "The review operation failed.")

    assert screen.button("openSavedReview").isEnabled()
    assert "unexpected failure" in caplog.text


@pytest.mark.parametrize(
    ("error", "message"),
    (
        (TakeAudioUnavailable("WAV unavailable."), "WAV unavailable."),
        (TakeReviewStorageError("Could not read the WAV."), "Could not read the WAV."),
        (RuntimeError("unexpected"), "The audition audio could not be loaded."),
    ),
)
def test_audition_failure_keeps_the_new_review_evidence_and_clears_old_audio(
    open_take: Screen,
    error: Exception,
    message: str,
) -> None:
    open_take.get_saved.return_value = replace(REVIEW, audio_revision="another-audio")
    open_take.get_audio.side_effect = error

    open_take.open_saved_review()

    assert open_take.status() == f"Saved review opened. {message}"
    assert not open_take.button("playTake").isEnabled()
    assert not open_take.button("playFinding").isEnabled()
    assert not open_take.button("exportWav").isEnabled()
    evidence = open_take.evidence().toPlainText()
    assert "Audio revision: another-audio" in evidence
    assert "Missing word: with" in evidence


def test_screen_reports_media_failure(screen: Screen) -> None:
    screen.playback.on_error.call_args.args[0]("Could not decode WAV.")

    assert screen.status() == "Could not decode WAV."
    assert screen.window.findChild(QLabel, "reviewStatus").wordWrap()


def _initial_view() -> TakeReviewVm:
    return TakeReviewVm(
        take_id="",
        saved_review_id="",
        status="",
        evidence="",
        arrangement="",
        catalog=(),
        history=(),
        findings=(),
        finding_index=None,
        history_hint="Open a take to see its saved reviews.",
        history_hint_visible=True,
        browsed_take_id=None,
        history_review_id=None,
        idle=True,
        review_selected_enabled=False,
        open_browsed_enabled=False,
        open_history_enabled=False,
        play_take_enabled=False,
        play_finding_enabled=False,
        export_enabled=False,
        closed=False,
        audio_revisions=(),
        selected_audio_revision=None,
        repair_joins=(),
        repair_join_index=0,
        register_repair_enabled=False,
        delete_take_enabled=False,
        play_repair_join_enabled=False,
        keepers=KeeperPaneVm(
            available=False,
            audio_reference=None,
            can_compare=False,
            can_review=False,
            can_cite_blind_review=False,
            has_repair_joins=False,
            rubrics=(),
            finalist_rubric="",
            finalist_labels=(),
            finalist_index=None,
            finalist_evidence="",
            can_act_on_finalist=False,
            keeper_label="",
            can_act_on_keeper=False,
        ),
    )


def _window_presenter(views: BehaviorSubject[TakeReviewVm]) -> Mock:
    presenter = Mock(spec_set=TakeReviewPresenter)
    presenter.vm = views
    presenter.request_close.return_value = True
    return presenter


def test_window_applies_view_models_and_forwards_producer_input(
    qt_app: QApplication,
) -> None:
    initial = _initial_view()
    views = BehaviorSubject(initial)
    presenter = _window_presenter(views)
    window = TakeReviewWindow(presenter)
    take_id = window.findChild(QLineEdit, "takeId")
    status = window.findChild(QLabel, "reviewStatus")
    open_take = window.findChild(QPushButton, "openTake")
    try:
        views.on_next(replace(initial, take_id="take-one", status="Take opened."))

        assert take_id.text() == "take-one"
        assert status.text() == "Take opened."
        presenter.take_id_edited.assert_not_called()

        take_id.setText("take-two")
        presenter.take_id_edited.assert_called_once_with("take-two")
        open_take.click()
        presenter.open_take.assert_called_once_with()

        views.on_next(replace(initial, take_id="earlier-take", status="Take opened."))
        assert take_id.text() == "earlier-take"
        presenter.take_id_edited.assert_called_once_with("take-two")

        window.close()
        views.on_next(replace(initial, status="Another update."))
        assert status.text() == "Take opened."
    finally:
        window.close()


def test_window_shows_revision_choices_and_only_the_selected_revisions_joins(
    qt_app: QApplication,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    initial = _initial_view()
    views = BehaviorSubject(initial)
    presenter = _window_presenter(views)
    window = TakeReviewWindow(presenter)
    revisions = window.findChild(QComboBox, "audioRevisions")
    join_input = window.findChild(QLineEdit, "repairJoinTimes")
    joins = window.findChild(QListWidget, "repairJoins")
    register = window.findChild(QPushButton, "registerRepair")
    play_join = window.findChild(QPushButton, "playRepairJoin")
    monkeypatch.setattr(
        QFileDialog, "getOpenFileName", Mock(return_value=("rendered.wav", ""))
    )
    window.show()
    try:
        assert not register.isEnabled()
        assert not joins.isVisible()
        original = AudioRevisionRow("original-audio", "Original")
        opened = replace(
            initial,
            audio_revisions=(original,),
            selected_audio_revision="original-audio",
            register_repair_enabled=True,
        )
        views.on_next(opened)
        assert revisions.currentData() == "original-audio"
        assert not revisions.isEnabled()
        assert join_input.isEnabled()
        join_input.setText("800, 2200")
        first_revision = QPersistentModelIndex(revisions.model().index(0, 0))
        views.on_next(
            replace(
                opened,
                selected_audio_revision="-".join(("original", "audio")),
                audio_revisions=tuple([original]),
            )
        )
        assert first_revision.isValid()
        assert join_input.text() == "800, 2200"
        register.click()
        cue_text, choose = presenter.register_repair.call_args.args
        assert cue_text == "800, 2200"
        assert choose() == "rendered.wav"

        working = replace(
            opened,
            status="Recording repair…",
            idle=False,
            register_repair_enabled=False,
        )
        views.on_next(working)
        assert join_input.text() == "800, 2200"
        assert not register.isEnabled()
        repaired = replace(
            opened,
            audio_revisions=(original, AudioRevisionRow("repair", "Repair 1")),
            selected_audio_revision="repair",
            repair_joins=(800, 2200),
            play_repair_join_enabled=True,
        )
        views.on_next(repaired)
        assert revisions.isEnabled()
        assert revisions.currentData() == "repair"
        assert join_input.text() == ""
        assert joins.isVisible()
        assert joins.currentItem().text() == "800 ms"
        presenter.select_audio_revision.assert_not_called()
        presenter.select_repair_join.assert_not_called()

        joins.setCurrentRow(1)
        presenter.select_repair_join.assert_called_once_with(1)
        first_join = QPersistentModelIndex(joins.model().index(0, 0))
        views.on_next(
            replace(repaired, repair_joins=tuple([800, 2200]), repair_join_index=1)
        )
        assert first_join.isValid()
        assert joins.currentItem().text() == "2200 ms"
        play_join.click()
        presenter.play_repair_join.assert_called_once_with()

        revisions.setCurrentIndex(0)
        presenter.select_audio_revision.assert_called_once_with("original-audio")
        views.on_next(
            replace(
                repaired,
                selected_audio_revision="original-audio",
                repair_joins=(),
                play_repair_join_enabled=False,
            )
        )
        assert not joins.isVisible()
        assert joins.count() == 0
        assert not play_join.isEnabled()
        views.on_next(initial)
        assert revisions.count() == 0
    finally:
        window.close()


def test_window_keeps_text_selections_when_only_the_status_changes(
    qt_app: QApplication,
) -> None:
    initial = replace(
        _initial_view(),
        take_id="selected-take",
        evidence="Omitted word",
        arrangement="Approved prompt\nKeep\u00a0the pulse.",
    )
    views = BehaviorSubject(initial)
    window = TakeReviewWindow(_window_presenter(views))
    take_id = window.findChild(QLineEdit, "takeId")
    evidence = window.findChild(QPlainTextEdit, "reviewEvidence")
    try:
        arrangement = window.findChild(QPlainTextEdit, "takeArrangement")
        arrangement.selectAll()
        take_id.setSelection(0, 8)
        cursor = evidence.textCursor()
        cursor.setPosition(7, QTextCursor.MoveMode.KeepAnchor)
        evidence.setTextCursor(cursor)

        views.on_next(replace(initial, status="Playing take."))

        assert arrangement.textCursor().hasSelection()
        assert take_id.selectedText() == "selected"
        assert evidence.textCursor().selectedText() == "Omitted"
    finally:
        window.close()


def test_window_replays_current_browser_and_history_selections(
    qt_app: QApplication,
) -> None:
    initial = replace(
        _initial_view(),
        catalog=(SongPassageRow("Song passage", ("earlier-take", "selected-take")),),
        history=(ReviewRow("earlier", "Earlier review"), ReviewRow("latest", "Latest")),
        findings=("With joy", "With hope"),
        finding_index=1,
        browsed_take_id="selected-take",
        history_review_id="latest",
    )
    views = BehaviorSubject(initial)
    presenter = _window_presenter(views)
    window = TakeReviewWindow(presenter)
    catalog = window.findChild(QTreeWidget, "takeBrowser")
    history = window.findChild(QListWidget, "reviewHistory")
    findings = window.findChild(QListWidget, "reviewFindings")
    try:
        assert catalog.currentItem().text(0) == "selected-take"
        assert history.currentItem().text() == "Latest"
        assert findings.currentItem().text() == "With hope"
        assert findings.wordWrap()
        presenter.select_browsed_take.assert_not_called()
        presenter.select_history_review.assert_not_called()

        views.on_next(
            replace(
                initial,
                browsed_take_id=None,
                history_review_id=None,
                findings=("Give thanks",),
                finding_index=0,
            )
        )

        assert not catalog.selectedItems()
        assert not history.selectedItems()
        assert findings.count() == 1
        assert findings.currentItem().text() == "Give thanks"
        presenter.select_finding.assert_not_called()
        presenter.select_browsed_take.assert_not_called()
        presenter.select_history_review.assert_not_called()
    finally:
        window.close()


def test_window_keeps_lists_scrolled_when_only_the_status_changes(
    qt_app: QApplication,
) -> None:
    initial = replace(
        _initial_view(),
        catalog=(
            SongPassageRow("Song passage", tuple(f"take-{i}" for i in range(80))),
        ),
        history=tuple(ReviewRow(f"review-{i}", f"Saved review {i}") for i in range(80)),
        findings=tuple(f"Missing phrase {i}" for i in range(80)),
        finding_index=0,
        browsed_take_id="take-0",
        history_review_id="review-0",
    )
    views = BehaviorSubject(initial)
    window = TakeReviewWindow(_window_presenter(views))
    catalog = window.findChild(QTreeWidget, "takeBrowser")
    history = window.findChild(QListWidget, "reviewHistory")
    findings = window.findChild(QListWidget, "reviewFindings")
    try:
        window.show()
        qt_app.processEvents()
        catalog_scroll = catalog.verticalScrollBar()
        history_scroll = history.verticalScrollBar()
        findings_scroll = findings.verticalScrollBar()
        catalog_scroll.setValue(catalog_scroll.maximum())
        history_scroll.setValue(history_scroll.maximum())
        findings_scroll.setValue(findings_scroll.maximum())
        catalog_position = catalog_scroll.value()
        history_position = history_scroll.value()
        findings_position = findings_scroll.value()
        assert catalog_position > 0
        assert history_position > 0
        assert findings_position > 0

        views.on_next(
            replace(
                initial,
                catalog=(*initial.catalog,),
                history=(*initial.history,),
                findings=(*initial.findings,),
                status="Playing take.",
            )
        )

        qt_app.processEvents()
        assert catalog_scroll.value() == catalog_position
        assert history_scroll.value() == history_position
        assert findings_scroll.value() == findings_position
    finally:
        window.close()
