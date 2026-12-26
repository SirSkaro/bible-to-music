from collections.abc import Callable
from pathlib import Path
from re import fullmatch

from PySide6.QtCore import QCoreApplication, QEvent, Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QFileDialog,
    QLabel,
    QLineEdit,
    QListWidget,
    QPlainTextEdit,
    QPushButton,
    QScrollArea,
    QSpinBox,
    QTreeWidget,
    QWidget,
)
from pytest import MonkeyPatch

from bible_music.app.take_review.ports.outbound import BlindListener
from bible_music.main.desktop import create_review_window


class QtTakeReviewDriver:
    def __init__(
        self,
        database: Path,
        wait_until: Callable[[Callable[[], bool]], bool],
        monkeypatch: MonkeyPatch,
        listener: BlindListener | None,
    ) -> None:
        self._database = database
        self._wait_until = wait_until
        self._monkeypatch = monkeypatch
        self._listener = listener
        self._window: QWidget | None = None

    def _review_window(self) -> QWidget:
        if self._window is None:
            self._window = create_review_window(self._database, listener=self._listener)
            self._window.show()
        return self._window

    def close(self) -> None:
        window = self._window
        if window is not None:
            if not window.close():
                assert self._wait_until(lambda: not window.isVisible()), self._status()
            self._window = None
            window.deleteLater()
            QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)

    def restart(self) -> None:
        self.close()
        self._review_window()

    def move_workspace(self, destination: Path) -> None:
        self.close()
        destination.mkdir()
        self._database = self._database.rename(destination / self._database.name)

    def _button(self, name: str) -> QPushButton:
        return self._review_window().findChild(QPushButton, name)

    def _status(self) -> str:
        return self._review_window().findChild(QLabel, "reviewStatus").text()

    def _click(self, action: str) -> str:
        button = self._button(action)
        assert button is not None, f"The window has no {action} action."
        assert button.isEnabled(), (button.text(), self._status())
        pane = self._review_window().findChild(QScrollArea, "keeperControls")
        if pane is not None and pane.isAncestorOf(button):
            pane.ensureWidgetVisible(button)
        QTest.mouseClick(button, Qt.MouseButton.LeftButton)
        assert self._wait_until(self._button("openTake").isEnabled), self._status()
        return self._status()

    def _choose_file(self, action: str, path: Path, dialog: str) -> str:
        def selected_file(*args: object) -> tuple[str, str]:
            return str(path), ""

        with self._monkeypatch.context() as chooser:
            chooser.setattr(QFileDialog, dialog, selected_file)
            return self._click(action)

    def open_take(self, take_id: str) -> None:
        field = self._review_window().findChild(QLineEdit, "takeId")
        field.clear()
        QTest.keyClicks(field, take_id)
        status = self._click("openTake")
        assert status.startswith("Take opened."), status

    def _audio_revisions(self) -> QComboBox:
        revisions = self._review_window().findChild(QComboBox, "audioRevisions")
        assert revisions is not None, "The window has no audio revision selector."
        return revisions

    def register_repair(self, wav: Path, *, joins_ms: tuple[int, ...]) -> str:
        field = self._review_window().findChild(QLineEdit, "repairJoinTimes")
        assert field is not None, "The window has no place to enter the repair joins."
        field.clear()
        QTest.keyClicks(field, ", ".join(str(position) for position in joins_ms))
        status = self._choose_file("registerRepair", wav, "getOpenFileName")
        assert status.startswith("Repair recorded."), status
        revision = self._audio_revisions().currentData()
        assert isinstance(revision, str) and revision, revision
        return revision

    def expect_repair_refused(self, wav: Path, reason: str) -> None:
        revisions = self._audio_revisions()
        before = revisions.count(), revisions.currentData()
        status = self._choose_file("registerRepair", wav, "getOpenFileName")
        assert reason in status, status
        assert (revisions.count(), revisions.currentData()) == before

    def select_audio_revision(self, revision: str) -> None:
        revisions = self._audio_revisions()
        index = revisions.findData(revision)
        assert index >= 0, f"Audio revision {revision!r} is unavailable."
        revisions.setCurrentIndex(index)
        assert self._wait_until(self._button("openTake").isEnabled), self._status()
        assert f"Audio revision: {revision}" in self.review_evidence().splitlines()

    def expect_parent_audio_revision(self, parent: str) -> None:
        evidence = self.review_evidence().splitlines()
        assert f"Parent audio revision: {parent}" in evidence, evidence

    def _repair_joins(self) -> QListWidget:
        joins = self._review_window().findChild(QListWidget, "repairJoins")
        assert joins is not None, "The window has no repair joins."
        return joins

    def expect_repair_joins(self, *joins_ms: int) -> None:
        joins = self._repair_joins()
        assert tuple(joins.item(row).text() for row in range(joins.count())) == tuple(
            f"{position} ms" for position in joins_ms
        )

    def play_repair_join(self, join_ms: int) -> None:
        joins = self._repair_joins()
        (item,) = joins.findItems(f"{join_ms} ms", Qt.MatchFlag.MatchExactly)
        joins.setCurrentItem(item)
        status = self._click("playRepairJoin")
        assert status == "Playing repair join.", status

    def play_take(self) -> None:
        status = self._click("playTake")
        assert status == "Playing take.", status

    def browse_song_passage(self, *, takes: tuple[str, ...]) -> None:
        status = self._click("browseTakes")
        assert status == "Takes listed.", status
        browser = self._review_window().findChild(QTreeWidget, "takeBrowser")
        assert browser.topLevelItemCount() == 1
        passage = browser.topLevelItem(0)
        assert passage.isExpanded()
        browser.setCurrentItem(passage)
        assert not self._button("openBrowsedTake").isEnabled()
        listed = tuple(
            passage.child(index).text(0) for index in range(passage.childCount())
        )
        assert listed == takes

    def open_browsed_take(self, take_id: str) -> None:
        browser = self._review_window().findChild(QTreeWidget, "takeBrowser")
        matches = browser.findItems(
            take_id, Qt.MatchFlag.MatchExactly | Qt.MatchFlag.MatchRecursive
        )
        (take,) = matches
        browser.setCurrentItem(take)
        status = self._click("openBrowsedTake")
        assert status.startswith("Take opened."), status

    def expect_repeated_lyrics(self, lyrics: str) -> None:
        arrangement = self._review_window().findChild(QPlainTextEdit, "takeArrangement")
        lines = arrangement.toPlainText().splitlines()
        occurrences = [line for line in lines if lyrics in line]
        assert len(occurrences) == 2, lines
        assert "repeat" in occurrences[1].casefold(), occurrences

    def open_review_from_history(
        self, *, outcome: str, review_id: str | None = None
    ) -> None:
        history = self._review_window().findChild(QListWidget, "reviewHistory")
        (item,) = tuple(
            history.item(row)
            for row in range(history.count())
            if review_id is None
            or history.item(row).data(Qt.ItemDataRole.UserRole) == review_id
        )
        assert outcome in item.text()
        history.setCurrentItem(item)
        status = self._click("openHistoryReview")
        assert status.startswith("Saved review opened."), status

    def expect_review_history(self, review_ids: tuple[str, ...]) -> None:
        history = self._review_window().findChild(QListWidget, "reviewHistory")
        items = tuple(history.item(row) for row in range(history.count()))
        assert (
            tuple(item.data(Qt.ItemDataRole.UserRole) for item in items) == review_ids
        )
        dates = tuple(item.text().partition(" · ")[0] for item in items)
        for date in dates:
            assert fullmatch(r"\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2} UTC", date), date

    def review_selected_take(self) -> str:
        status = self._click("reviewSelectedTake")
        assert status.startswith("Review saved."), status
        return self._review_window().findChild(QLineEdit, "savedReviewId").text()

    def open_saved_review(self, review_id: str) -> None:
        field = self._review_window().findChild(QLineEdit, "savedReviewId")
        field.clear()
        QTest.keyClicks(field, review_id)
        status = self._click("openSavedReview")
        assert status.startswith("Saved review opened."), status

    def export_wav(self, destination: Path) -> None:
        status = self._choose_file("exportWav", destination, "getSaveFileName")
        assert status.startswith("WAV exported."), status

    def compare_under_rubric(self, name: str, revision: str, criteria: str) -> None:
        self._click("showKeeperSelection")
        window = self._review_window()
        window.findChild(QLineEdit, "rubricName").setText(name)
        window.findChild(QLineEdit, "rubricRevision").setText(revision)
        window.findChild(QPlainTextEdit, "rubricCriteria").setPlainText(criteria)

    def judge_selected_revision(
        self, score: int, reason: str, *, checked_joins: bool = False
    ) -> None:
        window = self._review_window()
        window.findChild(QSpinBox, "rubricScore").setValue(score)
        window.findChild(QPlainTextEdit, "rubricReason").setPlainText(reason)
        window.findChild(QCheckBox, "fullMixAuditioned").setChecked(True)
        window.findChild(QCheckBox, "repairJoinsAuditioned").setChecked(checked_joins)
        status = self._click("recordRubricReview")
        assert status.startswith("Rubric review saved."), status

    def compare_finalists(self) -> None:
        status = self._click("compareFinalists")
        assert status.startswith("Finalists listed."), status

    def expect_finalists(self, *expected: tuple[str, str, int]) -> None:
        rows = self._review_window().findChild(QListWidget, "finalistList")
        assert tuple(rows.item(i).text() for i in range(rows.count())) == tuple(
            f"{take} · {revision} · {score}/100" for take, revision, score in expected
        )

    def audition_finalist(self, position: int) -> None:
        rows = self._review_window().findChild(QListWidget, "finalistList")
        rows.setCurrentRow(position - 1)
        assert self._click("auditionFinalist").startswith("Playing finalist.")

    def choose_finalist_as_keeper(self) -> None:
        status = self._click("chooseKeeper")
        assert status.startswith("Keeper saved."), status

    def expect_keeper(self, take: str, revision: str, score: int) -> None:
        keeper = self._review_window().findChild(QLabel, "savedKeeper")
        assert keeper.text() == f"Keeper · {take} · {revision} · {score}/100"

    def export_keeper(self, destination: Path) -> None:
        status = self._choose_file("exportKeeper", destination, "getSaveFileName")
        assert status.startswith("Keeper exported."), status

    def review_evidence(self) -> str:
        evidence = self._review_window().findChild(QPlainTextEdit, "reviewEvidence")
        return evidence.toPlainText()

    def expect_revisions(
        self,
        *,
        take_id: str,
        audio_revision: str,
        arrangement_id: str,
        arrangement_revision: str,
    ) -> None:
        evidence = self.review_evidence().splitlines()
        assert f"Take: {take_id}" in evidence, evidence
        assert f"Audio revision: {audio_revision}" in evidence, evidence
        arrangement = f"Arrangement: {arrangement_id} (revision {arrangement_revision})"
        assert arrangement in evidence, evidence

    def expect_observed_words(self, words: str) -> None:
        evidence = self.review_evidence().splitlines()
        assert f"Observed words: {words}" in evidence, evidence

    def expect_review_outcome(self, outcome: str) -> None:
        evidence = self.review_evidence().splitlines()
        assert f"Outcome: {outcome}" in evidence, evidence

    def expect_uncertain_vocal_parts(self, *parts: str) -> None:
        evidence = self.review_evidence().splitlines()
        assert "Vocal attribution unclear" in self._findings().currentItem().text()
        (listed_parts,) = (
            line.removeprefix("Possible vocal parts: ").split(", ")
            for line in evidence
            if line.startswith("Possible vocal parts: ")
        )
        assert sorted(listed_parts) == sorted(parts), evidence

    def expect_single_omission(
        self, word: str, *, inferred_window_ms: tuple[int, int]
    ) -> None:
        evidence = self.review_evidence().splitlines()
        assert "Outcome: Omitted lyrics" in evidence, evidence
        findings = [
            line
            for line in evidence
            if line.startswith(("Missing word:", "Audition window:"))
        ]
        start_ms, end_ms = inferred_window_ms
        assert findings == [
            f"Missing word: {word}",
            f"Audition window: {start_ms}–{end_ms} ms (inferred)",
        ], findings

    def expect_review_matches_arrangement(self) -> None:
        evidence = self.review_evidence().splitlines()
        assert "Outcome: Matches arrangement" in evidence, evidence
        assert not any(line.startswith("Missing word:") for line in evidence), evidence

    def _findings(self) -> QListWidget:
        findings = self._review_window().findChild(QListWidget, "reviewFindings")
        assert findings is not None, "The review has no selectable findings."
        return findings

    def expect_omissions_in_order(self, *lyrics: str) -> None:
        findings = self._findings()
        shown = tuple(
            findings.item(index).text().partition(" · ")[0]
            for index in range(findings.count())
        )
        assert shown == lyrics

    def select_omission(self, lyrics: str) -> None:
        findings = self._findings()
        (index,) = [
            index
            for index in range(findings.count())
            if findings.item(index).text().partition(" · ")[0] == lyrics
        ]
        findings.setCurrentRow(index)

    def expect_finding_count(self, count: int) -> None:
        assert self._findings().count() == count, self.review_evidence()

    def select_finding(self, position: int) -> None:
        self._findings().setCurrentRow(position - 1)

    def select_lyric_finding(
        self,
        position: int,
        *,
        kind: str,
        expected_lyrics: str,
        heard_lyrics: str,
        approximate_window_ms: tuple[int, int] | None,
    ) -> None:
        self.select_finding(position)
        evidence = self.review_evidence().splitlines()
        assert any(kind.casefold() in line.casefold() for line in evidence), evidence
        assert f"Expected lyrics: {expected_lyrics}" in evidence, evidence
        assert f"Heard lyrics: {heard_lyrics}" in evidence, evidence
        window = "timing unavailable"
        if approximate_window_ms is not None:
            start_ms, end_ms = approximate_window_ms
            window = f"{start_ms}–{end_ms} ms (approximate)"
        assert f"Audition window: {window}" in evidence, evidence

    def expect_inferred_audition_window(self, start_ms: int, end_ms: int) -> None:
        evidence = self.review_evidence().splitlines()
        assert f"Audition window: {start_ms}–{end_ms} ms (inferred)" in evidence

    def expect_wav_unavailable(self) -> None:
        assert "WAV unavailable" in self._status(), self._status()

    def expect_whole_take_playback_available(self) -> None:
        assert self._button("playTake").isEnabled(), self._status()

    def expect_audition_window(self, *, available: bool) -> None:
        assert self._button("playFinding").isEnabled() == available, self._status()

    def play_audition_window(self) -> None:
        status = self._click("playFinding")
        assert status == "Playing audition window.", status
