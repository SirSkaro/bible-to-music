from collections.abc import Callable, Iterator
from dataclasses import dataclass, replace
from pathlib import Path
from threading import Event
from unittest.mock import Mock

import pytest
from PySide6.QtCore import QThread, QTimer
from PySide6.QtWidgets import (
    QFileDialog,
    QLabel,
    QLineEdit,
    QPlainTextEdit,
    QPushButton,
)

from bible_music.app.take_review.commands import SaveTakeReviewCommand
from bible_music.app.take_review.errors import TakeReviewStorageError
from bible_music.app.take_review.ports.inbound import (
    AssessTakePort,
    GetSavedTakeReviewPort,
    SaveTakeReviewPort,
)
from bible_music.app.take_review.queries import AssessTakeQuery, GetSavedTakeReviewQuery
from bible_music.app.take_review.views import (
    AuditionWindowView,
    EvidenceSourceView,
    FindingView,
    ReviewOutcomeView,
    TakeReviewView,
    TimingPrecisionView,
)
from bible_music.desktop_adapter.playback import AudioPlayback
from bible_music.desktop_adapter.take_review import (
    AuditionFiles,
    PreparedReplay,
    TakeReviewWindow,
)
from bible_music.domain.arrangement import ArrangementRevision
from bible_music.domain.take import AudioRevisionRef
from bible_music.domain.take_review import EvidenceSource, ListenerObservation

pytestmark = [pytest.mark.component, pytest.mark.q2]
WAV = Path("/replay/take.wav")
WINDOW = AuditionWindowView(220, 1100, TimingPrecisionView.INFERRED)
REVISION = AudioRevisionRef("take-id", "audio-revision")
OBSERVATION = ListenerObservation(REVISION, "listener", EvidenceSource.FULL_MIX, ())
ASSESS = AssessTakeQuery("review-id", REVISION, OBSERVATION)
REVIEW = TakeReviewView(
    ASSESS.review_id,
    REVISION.take_id,
    REVISION.revision,
    "arrangement-id",
    "arrangement-revision",
    "listener",
    EvidenceSourceView.FULL_MIX,
    (),
    ReviewOutcomeView.OMISSION,
    (FindingView("with", 12, 0, WINDOW),),
)


def choose_file(monkeypatch: pytest.MonkeyPatch, path: str) -> None:
    def open_file(*args: object) -> tuple[str, str]:
        return path, ""

    monkeypatch.setattr(QFileDialog, "getOpenFileName", open_file)


@dataclass(frozen=True)
class Screen:
    window: TakeReviewWindow
    assess: Mock
    save: Mock
    get_saved: Mock
    files: Mock
    load_replay: Mock
    listen: Mock
    playback: Mock
    wait_until: Callable[[Callable[[], bool]], bool]

    def button(self, name: str) -> QPushButton:
        return self.window.findChild(QPushButton, name)

    def saved_id(self) -> QLineEdit:
        return self.window.findChild(QLineEdit, "savedReviewId")

    def evidence(self) -> QPlainTextEdit:
        return self.window.findChild(QPlainTextEdit, "reviewEvidence")

    def status(self) -> str:
        return self.window.findChild(QLabel, "reviewStatus").text()

    def wait_for_status(self, message: str) -> None:
        assert self.wait_until(lambda: self.status().startswith(message)), self.status()

    def click_and_wait(self, button: str, message: str) -> None:
        self.button(button).click()
        self.wait_for_status(message)


@pytest.fixture
def screen(qt_wait: Callable[[Callable[[], bool]], bool]) -> Iterator[Screen]:
    assess = Mock(spec_set=AssessTakePort, return_value=REVIEW)
    save = Mock(spec_set=SaveTakeReviewPort, return_value=REVIEW)
    get_saved = Mock(spec_set=GetSavedTakeReviewPort, return_value=REVIEW)
    files = Mock(spec_set=AuditionFiles)
    files.find.return_value = WAV
    playback = Mock(spec_set=AudioPlayback)
    replay = PreparedReplay(ASSESS, assess, save)
    load_replay = Mock(return_value=replay)
    listen = Mock(return_value=REVIEW)
    window = TakeReviewWindow(load_replay, get_saved, files, playback, replay, listen)
    try:
        yield Screen(
            window,
            assess,
            save,
            get_saved,
            files,
            load_replay,
            listen,
            playback,
            qt_wait,
        )
    finally:
        window.close()


def test_live_review_shows_progress_and_disables_repeated_listening(
    screen: Screen, monkeypatch: pytest.MonkeyPatch
) -> None:
    selected = Path("/takes/selected.json")
    listening = Event()
    complete = Event()

    def listen(path: Path) -> TakeReviewView:
        assert path == selected
        assert not QThread.isMainThread()
        listening.set()
        assert complete.wait(2)
        return REVIEW

    screen.listen.side_effect = listen
    choose_file(monkeypatch, str(selected))
    screen.button("listenToTake").click()
    try:
        assert listening.wait(2)
        assert not screen.button("listenToTake").isEnabled()
        assert screen.status() == "Listening to take…"
    finally:
        complete.set()
    screen.wait_for_status("Live review saved.")

    assert screen.button("listenToTake").isEnabled()


def test_producer_auditions_the_finding_from_the_live_review(
    screen: Screen, monkeypatch: pytest.MonkeyPatch
) -> None:
    live_revision = AudioRevisionRef("live-take", "live-audio-revision")
    live_wav = Path("/takes/live.wav")
    live_window = AuditionWindowView(400, 1450, TimingPrecisionView.INFERRED)
    screen.files.find.side_effect = {REVISION: WAV, live_revision: live_wav}.__getitem__
    screen.listen.return_value = replace(
        REVIEW,
        review_id="live-review",
        take_id=live_revision.take_id,
        audio_revision=live_revision.revision,
        findings=(FindingView("with", 12, 4, live_window),),
    )
    screen.click_and_wait("assessReplay", "Replay assessed.")
    choose_file(monkeypatch, "/takes/selected.json")

    screen.click_and_wait("listenToTake", "Live review saved.")

    assert screen.button("playFinding").isEnabled()
    assert "Arrangement placement: 5" in screen.evidence().toPlainText().splitlines()
    screen.click_and_wait("playFinding", "Playing audition window.")
    screen.playback.play.assert_called_once_with(live_wav, live_window)


def test_canceling_live_take_selection_does_not_start_a_listener(
    screen: Screen, monkeypatch: pytest.MonkeyPatch
) -> None:
    choose_file(monkeypatch, "")
    screen.button("listenToTake").click()

    assert screen.status() == ""
    screen.listen.assert_not_called()


def test_producer_auditions_the_finding_on_the_exact_audio_revision(
    screen: Screen,
) -> None:
    assert not screen.button("playFinding").isEnabled()
    screen.click_and_wait("assessReplay", "Replay assessed.")
    screen.click_and_wait("playFinding", "Playing audition window.")

    screen.assess.assert_called_once_with(ASSESS)
    screen.files.find.assert_called_with(REVISION)
    screen.playback.play.assert_called_once_with(WAV, WINDOW)
    evidence = screen.evidence().toPlainText()
    assert evidence.index("220–1100 ms (inferred)") < evidence.index("Audio revision:")
    assert screen.evidence().isReadOnly()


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
    screen.click_and_wait("assessReplay", "Replay assessed.")
    screen.click_and_wait("playTake", "Playing take.")

    screen.playback.play.assert_called_once_with(WAV, None)
    assert lookup_threads and not any(lookup_threads)
    assert playback_threads == [True]


def test_producer_plays_and_stops_the_whole_take_without_finding_timing(
    screen: Screen,
) -> None:
    screen.assess.return_value = replace(
        REVIEW, findings=(FindingView("with", 12, 0, None),)
    )
    assert not screen.button("playTake").isEnabled()
    assert not screen.button("stopPlayback").isEnabled()

    screen.click_and_wait("assessReplay", "Replay assessed.")
    screen.click_and_wait("playTake", "Playing take.")
    screen.playback.stop.reset_mock()
    screen.button("stopPlayback").click()

    screen.playback.play.assert_called_once_with(WAV, None)
    screen.playback.stop.assert_called_once_with()
    assert not screen.button("playFinding").isEnabled()
    assert "timing unavailable" in screen.evidence().toPlainText()


def test_producer_can_save_the_evidence_from_the_current_replay(screen: Screen) -> None:
    assert not screen.button("saveReview").isEnabled()
    screen.click_and_wait("assessReplay", "Replay assessed.")
    screen.click_and_wait("saveReview", "Review saved.")

    screen.save.assert_called_once_with(
        SaveTakeReviewCommand(
            "review-id",
            REVISION,
            OBSERVATION,
            ArrangementRevision("arrangement-id", "arrangement-revision"),
        )
    )
    assert screen.status() == "Review saved."
    assert not screen.button("saveReview").isEnabled()


def test_producer_can_audition_a_saved_review_with_its_wav(screen: Screen) -> None:
    screen.saved_id().setText(" review-id ")
    screen.click_and_wait("openSavedReview", "Saved review opened.")
    assert screen.status() == "Saved review opened."
    screen.click_and_wait("playFinding", "Playing audition window.")

    screen.get_saved.assert_called_once_with(GetSavedTakeReviewQuery("review-id"))
    screen.playback.play.assert_called_once_with(WAV, WINDOW)
    assert not screen.button("saveReview").isEnabled()


def test_blank_saved_review_id_prompts_for_an_identity(screen: Screen) -> None:
    screen.saved_id().setText(" ")
    screen.button("openSavedReview").click()

    assert screen.status() == "Enter a saved review ID."
    screen.get_saved.assert_not_called()


def test_review_shows_a_save_failure_and_leaves_the_assessment_available(
    screen: Screen,
) -> None:
    screen.save.side_effect = TakeReviewStorageError("Could not save this review.")
    screen.click_and_wait("assessReplay", "Replay assessed.")
    screen.click_and_wait("saveReview", "Could not save this review.")

    assert "Missing word: with" in screen.evidence().toPlainText()
    assert screen.button("saveReview").isEnabled()


def test_open_replay_assesses_the_selected_manifest(
    screen: Screen,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    choose_file(monkeypatch, "/replays/selected.json")
    screen.assess.return_value = replace(
        REVIEW, outcome=ReviewOutcomeView.MATCH, findings=()
    )

    screen.click_and_wait("openReplay", "Replay assessed.")

    screen.load_replay.assert_called_once_with(Path("/replays/selected.json"))
    screen.assess.assert_called_once_with(ASSESS)
    assert "Matches arrangement" in screen.evidence().toPlainText()
    assert screen.button("saveReview").isEnabled()


def test_invalid_replay_leaves_the_current_review_available(
    screen: Screen,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    screen.click_and_wait("assessReplay", "Replay assessed.")
    evidence = screen.evidence().toPlainText()
    choose_file(monkeypatch, "/replays/invalid.json")
    screen.load_replay.side_effect = ValueError("The selected replay is invalid.")

    screen.click_and_wait("openReplay", "The selected replay is invalid.")

    assert screen.evidence().toPlainText() == evidence
    assert screen.button("saveReview").isEnabled()


def test_locating_a_wav_restores_audition_for_the_displayed_audio_revision(
    screen: Screen,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    assert not screen.button("locateWav").isEnabled()
    screen.files.find.return_value = None
    screen.saved_id().setText("review-id")
    screen.click_and_wait("openSavedReview", "Saved review opened.")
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
    screen.saved_id().setText("review-id")
    screen.click_and_wait("openSavedReview", "Saved review opened.")
    choose_file(monkeypatch, str(wrong_wav))

    screen.click_and_wait("locateWav", mismatch)

    screen.files.attach.assert_called_once_with(REVISION, wrong_wav)
    assert not screen.button("playTake").isEnabled()
    assert not screen.button("playFinding").isEnabled()


def test_canceling_the_replay_picker_leaves_the_current_review_available(
    screen: Screen,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    screen.click_and_wait("assessReplay", "Replay assessed.")
    choose_file(monkeypatch, "")

    screen.button("openReplay").click()

    screen.load_replay.assert_not_called()
    assert "Missing word: with" in screen.evidence().toPlainText()
    assert screen.button("saveReview").isEnabled()


def test_save_allows_the_window_to_process_events_while_sqlite_is_waiting(
    screen: Screen,
) -> None:
    screen.click_and_wait("assessReplay", "Replay assessed.")
    entered = Event()
    release = Event()
    on_main_thread: list[bool] = []

    def save_with_lock(command: SaveTakeReviewCommand) -> TakeReviewView:
        on_main_thread.append(QThread.isMainThread())
        entered.set()
        if not release.wait(timeout=1):
            raise ValueError("The event loop could not release the writer.")
        return REVIEW

    screen.save.side_effect = save_with_lock
    try:
        screen.button("saveReview").click()
        assert entered.wait(timeout=1)
        for action in (
            "saveReview",
            "openReplay",
            "assessReplay",
            "openSavedReview",
            "locateWav",
            "playTake",
            "playFinding",
            "stopPlayback",
        ):
            assert not screen.button(action).isEnabled(), action
        assert not screen.saved_id().isEnabled()
        QTimer.singleShot(0, release.set)
        screen.wait_for_status("Review saved.")
    finally:
        release.set()

    assert on_main_thread == [False]
    assert screen.button("openReplay").isEnabled()


def test_closing_the_window_lets_a_pending_save_finish(screen: Screen) -> None:
    screen.window.show()
    screen.click_and_wait("assessReplay", "Replay assessed.")
    release = Event()
    saved = Event()

    def finish_save(command: SaveTakeReviewCommand) -> TakeReviewView:
        if not release.wait(timeout=2):
            raise TimeoutError("The test did not release the save.")
        saved.set()
        return REVIEW

    screen.save.side_effect = finish_save
    screen.button("saveReview").click()
    try:
        assert not screen.window.close()
        assert screen.window.isVisible()
        assert screen.status().startswith("Finishing the current operation")
    finally:
        release.set()

    assert screen.wait_until(lambda: not screen.window.isVisible())
    assert saved.is_set()


def test_a_failed_save_keeps_the_review_open_when_closing(screen: Screen) -> None:
    screen.window.show()
    screen.click_and_wait("assessReplay", "Replay assessed.")
    release = Event()

    def fail_save(command: SaveTakeReviewCommand) -> TakeReviewView:
        if not release.wait(timeout=2):
            raise TimeoutError("The test did not release the save.")
        raise TakeReviewStorageError("Could not save this review.")

    screen.save.side_effect = fail_save
    screen.button("saveReview").click()
    try:
        assert not screen.window.close()
    finally:
        release.set()

    screen.wait_for_status("Could not save this review.")
    assert screen.window.isVisible()
    assert screen.button("saveReview").isEnabled()
    assert "Missing word: with" in screen.evidence().toPlainText()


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
    screen.click_and_wait("assessReplay", "Replay assessed.")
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
