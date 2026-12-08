from collections.abc import Callable, Iterator
from dataclasses import dataclass, replace
from pathlib import Path
from threading import Event
from unittest.mock import Mock

import pytest
from PySide6.QtCore import Qt, QThread, QTimer
from PySide6.QtWidgets import (
    QFileDialog,
    QLabel,
    QLineEdit,
    QListWidget,
    QPlainTextEdit,
    QPushButton,
    QTreeWidget,
)

from bible_music.app.take_review.commands import ListenToTakeCommand
from bible_music.app.take_review.errors import TakeReviewStorageError
from bible_music.app.take_review.ports.inbound import (
    BrowseTakesPort,
    ExportWavPort,
    GetSavedTakeReviewPort,
    GetTakePort,
    ListenToTakePort,
    ListSavedTakeReviewsPort,
)
from bible_music.app.take_review.queries import (
    GetSavedTakeReviewQuery,
    GetTakeQuery,
    ListSavedTakeReviewsQuery,
)
from bible_music.app.take_review.views import (
    ArrangementPlacementView,
    ArrangementView,
    AuditionWindowView,
    BrowseTakesView,
    EvidenceSourceView,
    FindingView,
    ReviewOutcomeView,
    SavedTakeReviewSummaryView,
    SavedTakeReviewsView,
    SongPassageTakesView,
    TakeReviewView,
    TakeView,
    TimingPrecisionView,
)
from bible_music.desktop_adapter.playback import AudioPlayback
from bible_music.desktop_adapter.take_review import AuditionFiles, TakeReviewWindow
from bible_music.domain.take import AudioRevisionRef

pytestmark = [pytest.mark.component, pytest.mark.q2]
WAV = Path("/recordings/take.wav")
WINDOW = AuditionWindowView(220, 1100, TimingPrecisionView.INFERRED)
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
    (FindingView("with", 12, 3, WINDOW),),
)
TAKE = TakeView(
    REVIEW.take_id,
    REVIEW.audio_revision,
    REVIEW.arrangement_id,
    REVIEW.arrangement_revision,
    ArrangementView(
        (ArrangementPlacementView("Verse", "lead", ("with", "joy"), False),)
    ),
)
SAVED_SUMMARY = SavedTakeReviewSummaryView(
    "earlier-review",
    "Earlier listener",
    EvidenceSourceView.FULL_MIX,
    ReviewOutcomeView.MATCH,
)


def choose_file(monkeypatch: pytest.MonkeyPatch, path: str) -> None:
    def open_file(*args: object) -> tuple[str, str]:
        return path, ""

    monkeypatch.setattr(QFileDialog, "getOpenFileName", open_file)


@dataclass(frozen=True)
class Screen:
    window: TakeReviewWindow
    browse_takes: Mock
    get_take: Mock
    get_saved: Mock
    list_saved_reviews: Mock
    listen: Mock
    files: Mock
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
    browse_takes = Mock(spec_set=BrowseTakesPort, return_value=BrowseTakesView(()))
    get_take = Mock(spec_set=GetTakePort, return_value=TAKE)
    get_saved = Mock(spec_set=GetSavedTakeReviewPort, return_value=REVIEW)
    list_saved_reviews = Mock(
        spec_set=ListSavedTakeReviewsPort,
        return_value=SavedTakeReviewsView((SAVED_SUMMARY,)),
    )
    listen = Mock(spec_set=ListenToTakePort, return_value=REVIEW)
    files = Mock(spec_set=AuditionFiles)
    files.find.return_value = WAV
    playback = Mock(spec_set=AudioPlayback)
    window = TakeReviewWindow(
        get_take,
        get_saved,
        files,
        playback,
        Mock(spec_set=ExportWavPort),
        listen,
        browse_takes=browse_takes,
        list_saved_reviews=list_saved_reviews,
    )
    try:
        yield Screen(
            window,
            browse_takes,
            get_take,
            get_saved,
            list_saved_reviews,
            listen,
            files,
            playback,
            qt_wait,
        )
    finally:
        window.close()


@pytest.fixture
def open_take(screen: Screen) -> Screen:
    screen.take_id().setText(TAKE.take_id)
    screen.click_and_wait("openTake", "Take opened.")
    return screen


def test_the_workspace_opens_registered_takes_and_saved_reviews(screen: Screen) -> None:
    assert screen.button("openTake").isEnabled()
    assert screen.button("openSavedReview").isEnabled()
    for action in (
        "openReplay",
        "assessReplay",
        "listenToTake",
        "importTake",
        "saveReview",
    ):
        assert screen.window.findChild(QPushButton, action) is None


def test_the_producer_opens_a_registered_take_from_its_song_passage(
    screen: Screen,
) -> None:
    screen.click_and_wait("browseTakes", "No registered takes.")
    screen.browse_takes.return_value = BrowseTakesView(
        (SongPassageTakesView("plan", "2", "edition", 9, 16, (TAKE.take_id,)),)
    )
    screen.list_saved_reviews.return_value = SavedTakeReviewsView(())
    screen.click_and_wait("browseTakes", "Takes listed.")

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

    assert screen.take_id().text() == TAKE.take_id
    assert screen.arrangement().toPlainText() == "Verse · lead: with joy"
    assert screen.arrangement().isReadOnly()
    assert screen.history_hint().text() == "No saved reviews for this audio revision."
    assert not screen.history_hint().isHidden()
    assert not screen.button("openHistoryReview").isEnabled()
    screen.listen.assert_not_called()


@pytest.mark.parametrize(
    "unopened_id",
    [
        pytest.param("another-take", id="sorts-before-selected-id"),
        pytest.param("unopened-take", id="sorts-after-selected-id"),
    ],
)
def test_review_requires_opening_the_entered_take(
    open_take: Screen, unopened_id: str
) -> None:
    open_take.take_id().setText(unopened_id)
    assert not open_take.button("reviewSelectedTake").isEnabled()

    open_take.take_id().setText(TAKE.take_id)
    assert open_take.button("reviewSelectedTake").isEnabled()


def test_producer_reviews_and_auditions_the_exact_revision_from_history(
    open_take: Screen,
) -> None:
    open_take.click_and_wait("reviewSelectedTake", "Review saved.")
    assert open_take.history_ids() == ["earlier-review", "review-id"]
    open_take.history().setCurrentRow(1)
    assert open_take.button("openHistoryReview").isEnabled()
    open_take.click_and_wait("openHistoryReview", "Saved review opened.")
    open_take.click_and_wait("playFinding", "Playing audition window.")

    open_take.listen.assert_called_once_with(ListenToTakeCommand(REVISION))
    open_take.get_saved.assert_called_once_with(GetSavedTakeReviewQuery("review-id"))
    open_take.files.find.assert_called_with(REVISION)
    open_take.playback.play.assert_called_once_with(WAV, WINDOW)
    assert open_take.button("reviewSelectedTake").isEnabled()
    evidence = open_take.evidence().toPlainText()
    assert "Arrangement placement: 4" in evidence.splitlines()
    assert evidence.index("220–1100 ms (inferred)") < evidence.index("Audio revision:")
    assert open_take.evidence().isReadOnly()


def test_opening_a_take_leaves_reviewing_an_explicit_action(screen: Screen) -> None:
    take_id = " take-id "
    screen.get_take.return_value = replace(TAKE, take_id=take_id)
    screen.open_saved_review()
    screen.get_saved.reset_mock()
    screen.files.find.reset_mock()
    screen.take_id().setText(take_id)

    screen.click_and_wait("openTake", "Take opened.")

    screen.get_take.assert_called_once_with(GetTakeQuery(take_id))
    screen.list_saved_reviews.assert_called_once_with(
        ListSavedTakeReviewsQuery(AudioRevisionRef(take_id, "audio-revision"))
    )
    assert screen.history_ids() == ["earlier-review"]
    assert "Matches arrangement · Earlier listener · full mix" in (
        screen.history().item(0).text()
    )
    assert "Earlier listener" in screen.history().item(0).toolTip()
    assert screen.history_hint().isHidden()
    screen.get_saved.assert_not_called()
    screen.files.find.assert_not_called()
    screen.listen.assert_not_called()
    assert screen.evidence().toPlainText().splitlines() == [
        f"Take: {take_id}",
        "Audio revision: audio-revision",
        "Arrangement: arrangement-id (revision arrangement-revision)",
    ]
    assert screen.button("reviewSelectedTake").isEnabled()
    assert not screen.button("playTake").isEnabled()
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
    open_take.get_saved.return_value = replace(
        REVIEW,
        take_id=reviewed_take.take_id,
        audio_revision=reviewed_take.audio_revision,
        arrangement_id=reviewed_take.arrangement_id,
        arrangement_revision=reviewed_take.arrangement_revision,
    )

    open_take.open_saved_review()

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
    open_take.listen.assert_not_called()


def test_producer_reconnects_the_wav_before_reviewing_the_take(
    open_take: Screen, monkeypatch: pytest.MonkeyPatch
) -> None:
    moved_wav = Path("/relocated/take.wav")
    choose_file(monkeypatch, str(moved_wav))

    open_take.click_and_wait("locateWav", "WAV located.")

    open_take.files.attach.assert_called_once_with(REVISION, moved_wav)
    assert open_take.button("reviewSelectedTake").isEnabled()
    assert not open_take.button("playTake").isEnabled()


def test_empty_take_id_prompts_for_an_identity(screen: Screen) -> None:
    screen.take_id().setText(" ")
    screen.button("openTake").click()

    assert screen.status() == "Enter a take ID."
    screen.get_take.assert_not_called()


def test_producer_can_play_full_take_even_with_an_audition_window(
    screen: Screen,
) -> None:
    lookup_threads: list[bool] = []
    playback_threads: list[bool] = []

    def find_wav(revision: AudioRevisionRef) -> Path:
        lookup_threads.append(QThread.isMainThread())
        return WAV

    def play_wav(path: Path, window: AuditionWindowView | None) -> None:
        playback_threads.append(QThread.isMainThread())

    screen.files.find.side_effect = find_wav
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
        REVIEW, findings=(FindingView("with", 12, 0, None),)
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


def test_producer_can_audition_a_saved_review_with_its_wav(screen: Screen) -> None:
    screen.saved_id().setText(" review-id ")
    screen.click_and_wait("openSavedReview", "Saved review opened.")
    assert screen.status() == "Saved review opened."
    screen.click_and_wait("playFinding", "Playing audition window.")

    screen.get_saved.assert_called_once_with(GetSavedTakeReviewQuery("review-id"))
    screen.playback.play.assert_called_once_with(WAV, WINDOW)


def test_blank_saved_review_id_prompts_for_an_identity(screen: Screen) -> None:
    screen.saved_id().setText(" ")
    screen.button("openSavedReview").click()

    assert screen.status() == "Enter a saved review ID."
    screen.get_saved.assert_not_called()


def test_locating_a_wav_restores_audition_for_the_displayed_audio_revision(
    screen: Screen,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    assert not screen.button("locateWav").isEnabled()
    screen.files.find.return_value = None
    screen.open_saved_review()
    assert not screen.button("playFinding").isEnabled()
    choose_file(monkeypatch, "/relocated/take.wav")

    screen.click_and_wait("locateWav", "WAV located.")

    screen.files.attach.assert_called_once_with(REVISION, Path("/relocated/take.wav"))
    assert screen.button("playFinding").isEnabled()
    assert "Missing word: with" in screen.evidence().toPlainText()


def test_producer_cannot_attach_a_wav_from_a_different_revision(
    screen: Screen, monkeypatch: pytest.MonkeyPatch
) -> None:
    wrong_wav = Path("/other/take.wav")
    mismatch = "The selected WAV is unavailable or does not match this audio revision."
    screen.files.find.return_value = None
    screen.files.attach.side_effect = ValueError(mismatch)
    screen.open_saved_review()
    choose_file(monkeypatch, str(wrong_wav))

    screen.click_and_wait("locateWav", mismatch)

    screen.files.attach.assert_called_once_with(REVISION, wrong_wav)
    assert not screen.button("playTake").isEnabled()
    assert not screen.button("playFinding").isEnabled()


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
            "locateWav",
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


def test_audition_is_disabled_if_the_exact_wav_disappears(screen: Screen) -> None:
    screen.open_saved_review()
    screen.files.find.return_value = None
    screen.click_and_wait("playFinding", "WAV unavailable for this audio revision.")

    screen.playback.play.assert_not_called()
    assert not screen.button("playTake").isEnabled()
    assert not screen.button("playFinding").isEnabled()
    assert "Missing word: with" in screen.evidence().toPlainText()


def test_screen_reports_media_failure(screen: Screen) -> None:
    screen.playback.on_error.call_args.args[0]("Could not decode WAV.")

    assert screen.status() == "Could not decode WAV."
    assert screen.window.findChild(QLabel, "reviewStatus").wordWrap()
