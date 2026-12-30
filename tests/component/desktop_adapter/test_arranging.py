from collections.abc import Callable, Iterator
from copy import replace
from unittest.mock import Mock

import pytest
from PySide6.QtWidgets import (
    QApplication,
    QCheckBox,
    QComboBox,
    QLabel,
    QLineEdit,
    QPlainTextEdit,
    QPushButton,
    QSpinBox,
    QTabWidget,
)

from bible_music.app.arranging.commands import (
    ApproveArrangementCommand,
    PreviewArrangementCommand,
)
from bible_music.app.arranging.views import (
    ArrangementView,
    BriefView,
    DirectionView,
    LatestArrangementView,
    PlacementView,
)
from bible_music.app.generation.commands import ResumeGenerationCommand
from bible_music.app.generation.queries import InspectGenerationQuery
from bible_music.app.generation.views import (
    AllowanceView,
    GenerationHistoryEntryView,
    GenerationHistoryView,
    GenerationInspectionView,
    GenerationOfferView,
    GenerationProgressView,
    OfferKind,
    RequestPreviewView,
)
from bible_music.desktop_adapter.arrangement_gateway import QtArrangementGateway
from bible_music.desktop_adapter.arrangement_presenter import (
    Arrangement,
    ArrangementGateway,
    ArrangementPresenter,
    ArrangementVm,
)
from bible_music.desktop_adapter.arranging import ArrangementEditor
from bible_music.desktop_adapter.generation_presenter import (
    GenerationInspection,
    HistoryEntry,
    Offer,
)
from bible_music.desktop_adapter.objective_presenter import (
    Batch,
    BatchOffer,
    Generator,
    ObjectiveInspection,
)
from bible_music.domain.arrangement import ArrangementRevision
from bible_music.domain.creative_direction import (
    Authority,
    Direction,
    Latitude,
    ProducerBrief,
    Structure,
)
from bible_music.domain.scripture import (
    PassagePlanRevision,
    ScriptureRange,
    SongPassage,
)
from bible_music.domain.usd import USD
from tests.fixtures.arrangement_presentations import JAZZ_CHORUS, SHARED_REFRAIN
from tests.fixtures.generation_presentations import PREVIEW, completed_generation

pytestmark = [pytest.mark.component, pytest.mark.q2]

SONG = SongPassage(PassagePlanRevision("plan", "2"), ScriptureRange("edition", 4, 8))
NEXT_SONG = SongPassage(SONG.plan_revision, ScriptureRange("edition", 8, 9))
FOLK_CHORUS = ArrangementView(
    "fifth",
    "1",
    "Single terminal chorus",
    "Acoustic folk",
    "Quiet acoustic guitar",
    (
        PlacementView("Verse", "Lead", "We sing", "Scripture", 4, 6),
        PlacementView("Chorus", "All", "with joy.", "Scripture", 6, 8),
    ),
    BriefView(
        DirectionView("Fixed", "Single terminal chorus"),
        DirectionView("Fixed", "Acoustic folk"),
        DirectionView("Delegated", ""),
        "Balanced",
        "",
    ),
)


def inspection(
    offer: GenerationOfferView, *operations: GenerationProgressView
) -> GenerationInspectionView:
    return GenerationInspectionView(
        offer,
        GenerationHistoryView(
            tuple(
                GenerationHistoryEntryView(item, item.outstanding)
                for item in operations
            )
        ),
    )


def speech(
    count: int,
    allowance: AllowanceView | None = None,
    operations: tuple[GenerationProgressView, ...] = (),
    *,
    refusal: str | None = None,
) -> GenerationInspectionView:
    return inspection(
        GenerationOfferView(OfferKind.FREE, count, 0, allowance, refusal), *operations
    )


@pytest.fixture
def connected_editor(qt_app: QApplication) -> Iterator[tuple[ArrangementEditor, Mock]]:
    actions = Mock()
    actions.latest.return_value = LatestArrangementView(None)
    actions.preview.return_value = FOLK_CHORUS
    actions.approve.return_value = FOLK_CHORUS
    actions.inspect_generation.return_value = speech(1)
    gateway = QtArrangementGateway(
        actions.preview,
        actions.approve,
        actions.latest,
        actions.inspect_generation,
        actions.generate,
        actions.resume,
        inspect_batch=Mock(),
        delegate_batch=Mock(),
        intervene=Mock(),
        commission_next=Mock(),
        inspect_objective=actions.inspect_objective,
        save_objective=actions.save_objective,
    )
    editor = ArrangementEditor(ArrangementPresenter(gateway))
    gateway.setParent(editor)
    try:
        yield editor, actions
    finally:
        editor.close()
        editor.deleteLater()


@pytest.fixture
def arrangement_editor(
    connected_editor: tuple[ArrangementEditor, Mock],
    qt_wait: Callable[[Callable[[], bool]], bool],
) -> tuple[ArrangementEditor, Mock]:
    editor, actions = connected_editor
    editor.open_song(SONG, "Song passage 2", "We sing with joy.")
    assert qt_wait(editor.isEnabled)
    return editor, actions


def test_producer_approves_the_arrangement_they_previewed(
    arrangement_editor: tuple[ArrangementEditor, Mock],
    qt_wait: Callable[[Callable[[], bool]], bool],
) -> None:
    editor, actions = arrangement_editor
    approve = editor.findChild(QPushButton, "approveArrangement")
    assert not approve.isEnabled()
    editor.findChild(QComboBox, "structureAuthority").setCurrentText("Fixed")
    editor.findChild(QComboBox, "fixedStructure").setCurrentText(
        "Single terminal chorus"
    )
    editor.findChild(QComboBox, "genreAuthority").setCurrentText("Fixed")
    editor.findChild(QLineEdit, "genreDirection").setText("Acoustic folk")
    editor.findChild(QComboBox, "promptAuthority").setCurrentText("Delegated")
    editor.findChild(QPushButton, "previewArrangement").click()
    assert qt_wait(editor.isEnabled)
    actions.preview.assert_called_once_with(
        PreviewArrangementCommand(
            SONG,
            ProducerBrief(
                Direction(Authority.FIXED, Structure.TERMINAL.value),
                Direction(Authority.FIXED, "Acoustic folk"),
                Direction(Authority.DELEGATED),
            ),
        )
    )
    status = editor.findChild(QPlainTextEdit, "arrangementPreview")
    assert status.isReadOnly()
    assert "Prompt · Quiet acoustic guitar" in status.toPlainText()
    assert approve.isEnabled()
    approve.click()
    assert qt_wait(editor.isEnabled)
    actions.approve.assert_called_once_with(ApproveArrangementCommand(SONG, "fifth"))
    assert status.toPlainText().startswith("Approved")
    assert not approve.isEnabled()


def test_correcting_a_conflict_preserves_exact_prompt_text(
    arrangement_editor: tuple[ArrangementEditor, Mock],
    qt_wait: Callable[[Callable[[], bool]], bool],
) -> None:
    editor, actions = arrangement_editor
    editor.findChild(QComboBox, "genreAuthority").setCurrentText("Fixed")
    editor.findChild(QLineEdit, "genreDirection").setText("Jazz")
    editor.findChild(QComboBox, "promptAuthority").setCurrentText("Fixed")
    prompt = editor.findChild(QPlainTextEdit, "promptDirection")
    prompt.setPlainText("Genre: Folk\nQuiet")
    preview = editor.findChild(QPushButton, "previewArrangement")
    preview.click()
    assert qt_wait(editor.isEnabled)
    description = editor.findChild(QPlainTextEdit, "arrangementPreview").toPlainText()
    assert "Jazz" in description and "Folk" in description
    assert not editor.findChild(QPushButton, "approveArrangement").isEnabled()
    actions.preview.assert_not_called()
    corrected = "  Genre: Jazz\n\u00a0 Quiet.  "
    actions.preview.return_value = replace(
        FOLK_CHORUS,
        genre="Jazz",
        prompt=corrected,
        brief=BriefView(
            DirectionView("Delegated", ""),
            DirectionView("Fixed", "Jazz"),
            DirectionView("Fixed", corrected),
            "Balanced",
            "",
        ),
    )
    prompt.setPlainText(corrected)
    preview.click()
    assert qt_wait(editor.isEnabled)
    assert actions.preview.call_args.args[0].brief.prompt == Direction(
        Authority.FIXED, "  Genre: Jazz\n\u00a0 Quiet.  "
    )


def test_changing_latitude_after_reopening_preserves_the_guidance_prompt_and_refrain(
    connected_editor: tuple[ArrangementEditor, Mock],
    qt_wait: Callable[[Callable[[], bool]], bool],
) -> None:
    editor, actions = connected_editor
    approval = ArrangementView(
        "sixth",
        "1",
        "Shared custom refrain",
        "Acoustic folk",
        "  Begin\u00a0softly.\n\nBuild.  ",
        (
            PlacementView("Verse", "Lead", "We sing with joy.", "Scripture", 4, 8),
            PlacementView(
                "Refrain", "All", "Remember, remember!", "Custom refrain", None, None
            ),
        ),
        BriefView(
            DirectionView("Guided", "Use the shared refrain"),
            DirectionView("Guided", "Acoustic"),
            DirectionView("Fixed", "  Begin\u00a0softly.\n\nBuild.  "),
            "Wide",
            "Remember, remember!",
        ),
    )
    actions.latest.return_value = LatestArrangementView(approval)
    actions.preview.return_value = replace(
        approval,
        arrangement_id="seventh",
        brief=replace(approval.brief, latitude="Narrow"),
    )
    editor.open_song(SONG, "Song passage 2", "We sing with joy.")
    assert qt_wait(editor.isEnabled)
    latitude = editor.findChild(QComboBox, "creativeLatitude")
    assert latitude.currentText() == "Wide"
    latitude.setCurrentText("Narrow")
    editor.findChild(QPushButton, "previewArrangement").click()
    assert qt_wait(editor.isEnabled)
    actions.preview.assert_called_once_with(
        PreviewArrangementCommand(
            SONG,
            ProducerBrief(
                Direction(Authority.GUIDED, "Use the shared refrain"),
                Direction(Authority.GUIDED, "Acoustic"),
                Direction(Authority.FIXED, "  Begin\u00a0softly.\n\nBuild.  "),
                Latitude.NARROW,
                "Remember, remember!",
            ),
        )
    )


class SongEditor:
    """Exercise Qt signals with an explicit reply to each presenter request."""

    def __init__(self) -> None:
        self.gateway = Mock(spec_set=ArrangementGateway)
        self.offer = Offer("free", 1, 0, None)
        self.gateway.inspect_generation.side_effect = (
            lambda song, approval, loaded, failed: loaded(
                GenerationInspection(self.offer, ())
            )
        )
        self.presenter = ArrangementPresenter[SongPassage](self.gateway)
        self.editor = ArrangementEditor(self.presenter)
        self.approve = self.editor.findChild(QPushButton, "approveArrangement")
        self.preview = self.editor.findChild(QPushButton, "previewArrangement")
        self.description = self.editor.findChild(QPlainTextEdit, "arrangementPreview")

    def open(self, approval: Arrangement) -> None:
        self.editor.open_song(SONG, "Song passage 2", "We sing with joy.")
        _, loaded, _ = self.gateway.latest.call_args.args
        loaded(approval)

    def preview_again(self, approval: Arrangement) -> None:
        self.open(approval)
        self.preview.click()
        _, _, proposed, _ = self.gateway.preview.call_args.args
        proposed(replace(approval, arrangement_id="new-preview"))
        assert self.approve.isEnabled()


@pytest.fixture
def song_editor(qt_app: QApplication) -> Iterator[SongEditor]:
    screen = SongEditor()
    try:
        yield screen
    finally:
        screen.editor.close()
        screen.editor.deleteLater()


@pytest.mark.parametrize(
    ("approval", "choice", "value"),
    [
        pytest.param(
            SHARED_REFRAIN, "structureAuthority", "Fixed", id="structure-authority"
        ),
        pytest.param(JAZZ_CHORUS, "fixedStructure", "Verse only", id="fixed-structure"),
        pytest.param(SHARED_REFRAIN, "genreAuthority", "Fixed", id="genre-authority"),
        pytest.param(
            SHARED_REFRAIN, "promptAuthority", "Guided", id="prompt-authority"
        ),
        pytest.param(
            SHARED_REFRAIN, "creativeLatitude", "Narrow", id="creative-latitude"
        ),
    ],
)
def test_changing_a_choice_withdraws_the_preview(
    song_editor: SongEditor,
    approval: Arrangement,
    choice: str,
    value: str,
) -> None:
    song_editor.preview_again(approval)
    song_editor.editor.findChild(QComboBox, choice).setCurrentText(value)
    assert not song_editor.approve.isEnabled()
    assert not song_editor.description.toPlainText()


@pytest.mark.parametrize(
    ("field", "text"),
    [
        pytest.param("structureGuidance", "Repeat the chorus", id="structure-guidance"),
        pytest.param("genreDirection", "Bluegrass", id="genre-guidance"),
        pytest.param("authorizedRefrain", "", id="revoke-refrain"),
    ],
)
def test_editing_a_direction_withdraws_the_preview(
    song_editor: SongEditor,
    field: str,
    text: str,
) -> None:
    song_editor.preview_again(SHARED_REFRAIN)
    song_editor.editor.findChild(QLineEdit, field).setText(text)
    assert not song_editor.approve.isEnabled()
    assert not song_editor.description.toPlainText()


def test_opening_another_song_clears_the_unsaved_preview_and_directions(
    song_editor: SongEditor,
) -> None:
    song_editor.preview_again(JAZZ_CHORUS)
    editor = song_editor.editor
    editor.open_song(NEXT_SONG, "Song passage 3", "Remember.")
    song, loaded, _ = song_editor.gateway.latest.call_args.args
    assert song == NEXT_SONG
    loaded(None)
    assert not song_editor.approve.isEnabled()
    assert not song_editor.description.toPlainText()
    genre = editor.findChild(QLineEdit, "genreDirection")
    prompt = editor.findChild(QPlainTextEdit, "promptDirection")
    assert genre.text() == ""
    assert not genre.isEnabled()
    assert prompt.toPlainText() == ""
    assert not prompt.isEnabled()
    assert not editor.findChild(QComboBox, "fixedStructure").isEnabled()
    song_editor.gateway.approve.assert_not_called()


def test_restoring_an_approval_does_not_count_as_an_edit(
    song_editor: SongEditor,
) -> None:
    edits = Mock()
    song_editor.editor.findChild(QLineEdit, "genreDirection").textChanged.connect(edits)
    song_editor.open(JAZZ_CHORUS)
    edits.assert_not_called()
    description = song_editor.description.toPlainText()
    assert description.startswith("Approved arrangement · fifth · revision 3")
    late_subscriber: list[ArrangementVm] = []
    with song_editor.presenter.vm.subscribe(late_subscriber.append):
        assert late_subscriber[-1].description == description
    assert not song_editor.approve.isEnabled()


def test_the_reopened_song_shows_the_saved_directions(song_editor: SongEditor) -> None:
    song_editor.open(JAZZ_CHORUS)
    editor = song_editor.editor
    assert (
        editor.findChild(QComboBox, "fixedStructure").currentText()
        == "Single terminal chorus"
    )
    assert editor.findChild(QComboBox, "genreAuthority").currentText() == "Guided"
    assert editor.findChild(QLineEdit, "genreDirection").text() == "Try EDM"
    assert editor.findChild(QComboBox, "promptAuthority").currentText() == "Fixed"
    assert editor.findChild(QPlainTextEdit, "promptDirection").isEnabled()


def test_guided_structure_shows_the_guidance_in_place_of_the_fixed_choice(
    song_editor: SongEditor,
) -> None:
    song_editor.open(SHARED_REFRAIN)
    editor = song_editor.editor
    editor.show()
    guide = editor.findChild(QLineEdit, "structureGuidance")
    assert guide.isVisible() and guide.isEnabled()
    assert not editor.findChild(QComboBox, "fixedStructure").isVisible()


def test_prompt_edits_withdraw_the_preview_but_keep_the_cursor_and_undo_history(
    song_editor: SongEditor,
) -> None:
    song_editor.preview_again(SHARED_REFRAIN)
    prompt = song_editor.editor.findChild(QPlainTextEdit, "promptDirection")
    cursor = prompt.textCursor()
    cursor.setPosition(8)
    prompt.setTextCursor(cursor)
    prompt.insertPlainText("very ")
    assert not song_editor.approve.isEnabled()
    assert not song_editor.description.toPlainText()
    assert prompt.textCursor().position() == 13
    prompt.undo()
    song_editor.preview.click()
    _, brief, proposed, _ = song_editor.gateway.preview.call_args.args
    assert brief.prompt.text == "  Begin\u00a0softly.\n\nBuild.  "
    proposed(SHARED_REFRAIN)


def test_another_song_cannot_replace_the_display_while_a_lookup_is_pending(
    song_editor: SongEditor,
) -> None:
    editor = song_editor.editor
    editor.open_song(SONG, "Song passage 2", "We sing with joy.")
    editor.open_song(NEXT_SONG, "Song passage 3", "Remember.")
    _, loaded, _ = song_editor.gateway.latest.call_args.args
    loaded(None)
    source = editor.findChild(QPlainTextEdit, "arrangedSongText")
    assert source.isReadOnly()
    assert source.toPlainText() == "We sing with joy."


def test_editor_shows_generation_only_for_an_approval_and_reports_refusal(
    arrangement_editor: tuple[ArrangementEditor, Mock],
    qt_wait: Callable[[Callable[[], bool]], bool],
) -> None:
    editor, actions = arrangement_editor
    editor.show()
    button = editor.findChild(QPushButton, "generateTake")
    assert not button.isVisible()
    editor.findChild(QPushButton, "previewArrangement").click()
    assert qt_wait(editor.isEnabled)
    assert not button.isVisible()
    editor.findChild(QPushButton, "approveArrangement").click()
    assert qt_wait(editor.isEnabled)
    assert button.isVisible() and button.isEnabled()
    assert "Start" in button.text()
    limit = editor.findChild(QSpinBox, "attemptsPerSong")
    assert limit.minimum() == 1 and limit.value() == 3
    limit.setValue(7)
    review = editor.findChild(QCheckBox, "automaticReview")
    assert review.isVisible() and not review.isChecked()
    review.click()
    actions.generate.side_effect = ValueError("Workspace recording limit reached.")
    button.click()
    assert not button.isEnabled()
    assert qt_wait(editor.isEnabled)
    command = actions.generate.call_args.args[0]
    assert command.automatic_review and not review.isChecked()
    assert command.song == SONG and command.attempts_per_song == 7
    assert command.approval == ArrangementRevision("fifth", "1")
    assert command.operation_id
    status = editor.findChild(QLabel, "generationStatus")
    assert status.isVisible() and status.text() == "Workspace recording limit reached."
    assert status.heightForWidth(120) > status.fontMetrics().height()
    assert button.isEnabled()


def test_reopening_an_approval_resumes_the_saved_run_and_can_exhaust_it(
    connected_editor: tuple[ArrangementEditor, Mock],
    qt_wait: Callable[[Callable[[], bool]], bool],
) -> None:
    editor, actions = connected_editor
    actions.latest.return_value = LatestArrangementView(FOLK_CHORUS)
    latest = GenerationProgressView(
        "run",
        "one",
        "fifth",
        "1",
        1,
        "SETTLED",
        0,
        0,
        False,
        (),
        ("original",),
        (),
        False,
        0,
        0,
        "maximum",
    )
    previous = tuple(
        replace(latest, operation_id=f"earlier-{i}", take_ids=(f"take-{i}",))
        for i in range(7)
    )
    actions.inspect_generation.side_effect = [
        speech(1, AllowanceView(8, 1, 0, 0, 0, 0), previous),
        speech(
            1,
            AllowanceView(8, 0, 0, 0, 0, 0),
            (*previous, latest),
            refusal="Insufficient attempts.",
        ),
    ]
    actions.generate.return_value = latest
    editor.open_song(SONG, "Song passage 2", "We sing with joy.")
    assert qt_wait(editor.isEnabled)
    selector = editor.findChild(QComboBox, "generationOperation")
    assert selector.currentText() == "Finished · Request earlier-6"
    selector.setCurrentIndex(2)
    actions.inspect_generation.assert_called_once_with(
        InspectGenerationQuery(SONG, ArrangementRevision("fifth", "1"))
    )
    button = editor.findChild(QPushButton, "generateTake")
    limit = editor.findChild(QSpinBox, "attemptsPerSong")
    assert not limit.isEnabled() and limit.value() == 8
    assert button.text() == "Generate take" and button.isEnabled()
    assert "1 attempt remaining" in editor.findChild(QLabel, "generationOffer").text()
    button.click()
    assert qt_wait(editor.isEnabled)
    assert actions.generate.call_args.args[0].attempts_per_song == 8
    assert not button.isEnabled()
    assert "0 attempts remaining" in editor.findChild(QLabel, "generationOffer").text()
    assert editor.findChild(QLabel, "generationStatus").text() == "Saved take original"
    assert selector.currentText() == "Finished · Request one"
    progress = editor.findChild(QLabel, "generationProgress")
    assert progress.wordWrap() and "1 of 1 recording saved" in progress.text()


def test_a_pair_shows_the_saved_take_and_explains_the_missing_recording(
    connected_editor: tuple[ArrangementEditor, Mock],
    qt_wait: Callable[[Callable[[], bool]], bool],
) -> None:
    editor, actions = connected_editor
    actions.latest.return_value = LatestArrangementView(FOLK_CHORUS)
    actions.inspect_generation.side_effect = [
        speech(2),
        speech(2, AllowanceView(3, 1, 0, 0, 0, 0), refusal="Insufficient attempts."),
    ]
    actions.generate.return_value = GenerationProgressView(
        "run",
        "pair",
        "fifth",
        "1",
        2,
        "SETTLED",
        0,
        0,
        False,
        ("first",),
        ("second",),
        ("Unreadable WAV.",),
        True,
        0,
        0,
        "maximum",
    )
    editor.open_song(SONG, "Song passage 2", "We sing with joy.")
    assert qt_wait(editor.isEnabled)
    button = editor.findChild(QPushButton, "generateTake")
    assert button.text() == "Start run and generate takes"
    button.click()
    assert qt_wait(editor.isEnabled)
    assert button.text() == "Generate takes" and not button.isEnabled()
    status = editor.findChild(QLabel, "generationStatus")
    assert (
        status.text()
        == "Saved take second · 1 of 2 recordings available Unreadable WAV."
    )


def test_selecting_an_earlier_request_preserves_the_text_being_inspected(
    song_editor: SongEditor,
) -> None:
    first = completed_generation(("one",))
    second = replace(first, operation_id="next", take_ids=("two",))
    offer = Offer("quoted", 1, 0, None, preview=PREVIEW, confirmation="solo")
    song_editor.gateway.inspect_generation.side_effect = (
        lambda song, approval, loaded, failed: loaded(
            GenerationInspection(
                offer,
                (
                    HistoryEntry(first, can_resume=False),
                    HistoryEntry(second, can_resume=False),
                ),
            )
        )
    )
    song_editor.open(JAZZ_CHORUS)
    editor = song_editor.editor
    request = editor.findChild(QPlainTextEdit, "requestPreview")
    tabs = editor.findChild(QTabWidget, "arrangementDetails")
    song_editor.description.selectAll()
    tabs.setCurrentWidget(request)
    request.selectAll()
    selector = editor.findChild(QComboBox, "generationOperation")
    assert selector.currentIndex() == 1
    selector.setCurrentIndex(0)
    assert request.textCursor().selectedText().endswith("Request lyrics")
    assert song_editor.description.textCursor().hasSelection()


def test_the_producer_selects_an_outstanding_request_after_a_different_approval(
    connected_editor: tuple[ArrangementEditor, Mock],
    qt_wait: Callable[[Callable[[], bool]], bool],
) -> None:
    editor, actions = connected_editor
    actions.latest.return_value = LatestArrangementView(FOLK_CHORUS)
    pending = GenerationProgressView(
        "run",
        "lost",
        "third",
        "7",
        2,
        "ACCEPTED",
        0,
        None,
        True,
        (),
        (),
        (),
        True,
        calculated_billionths=3_000_000_000,
        price_billionths=3_000_000_000,
        price_basis="estimate",
    )
    settled = replace(
        pending,
        status="SETTLED",
        calculated_billionths=0,
        charge_billionths=1_750_000_000,
        outstanding=False,
        awaiting_results=False,
        take_ids=("a", "b"),
    )
    newer = replace(
        settled, operation_id="recent", arrangement_id="fifth", take_ids=("c", "d")
    )
    actions.inspect_generation.side_effect = [
        speech(
            1,
            AllowanceView(4, 0, 5_000_000_000, 0, 0, 2_000_000_000, 3_000_000_000),
            (pending, newer),
            refusal="Insufficient attempts.",
        ),
        speech(
            1,
            AllowanceView(4, 0, 5_000_000_000, 1_750_000_000, 0, 3_250_000_000),
            (settled, newer),
            refusal="Insufficient attempts.",
        ),
    ]
    actions.resume.return_value = settled
    editor.open_song(SONG, "Song passage 2", "We sing with joy.")
    editor.show()
    assert qt_wait(editor.isEnabled)
    selector = editor.findChild(QComboBox, "generationOperation")
    assert selector.isVisible() and selector.count() == 2
    progress = editor.findChild(QLabel, "generationProgress")
    resume = editor.findChild(QPushButton, "resumeGeneration")
    assert "third" in progress.text()
    assert "Awaiting results" in progress.text()
    assert "$3.00 calculated" in progress.text()
    assert resume.isVisible() and resume.isEnabled()
    selector.setCurrentIndex(1)
    assert not resume.isVisible()
    assert "fifth" in progress.text()
    selector.setCurrentIndex(0)
    resume.click()
    assert qt_wait(editor.isEnabled)
    actions.resume.assert_called_once_with(ResumeGenerationCommand("run", "lost"))
    actions.generate.assert_not_called()
    assert not resume.isVisible()
    assert "$1.75 settled" in progress.text()
    assert "$3.00 estimate" in progress.text()


def test_resume_keeps_the_selected_request_when_other_jobs_are_still_pending(
    connected_editor: tuple[ArrangementEditor, Mock],
    qt_wait: Callable[[Callable[[], bool]], bool],
) -> None:
    editor, actions = connected_editor
    actions.latest.return_value = LatestArrangementView(FOLK_CHORUS)
    first = GenerationProgressView(
        "run",
        "first",
        "earlier",
        "3",
        2,
        "SETTLED",
        0,
        0,
        False,
        ("b",),
        ("a",),
        (),
        True,
        0,
        0,
        "maximum",
    )
    other = replace(first, operation_id="second", arrangement_id="later")
    done = replace(first, pending=(), take_ids=("a", "b"), outstanding=False)
    actions.inspect_generation.side_effect = [
        speech(
            1,
            AllowanceView(4, 0, 0, 0, 0, 0),
            (first, other),
            refusal="Insufficient attempts.",
        ),
        speech(
            1,
            AllowanceView(4, 0, 0, 0, 0, 0),
            (done, other),
            refusal="Insufficient attempts.",
        ),
    ]
    actions.resume.return_value = done
    editor.open_song(SONG, "Song passage 2", "We sing with joy.")
    editor.show()
    assert qt_wait(editor.isEnabled)
    selector = editor.findChild(QComboBox, "generationOperation")
    selector.setCurrentIndex(0)
    assert (
        "1 recording to retrieve"
        in editor.findChild(QLabel, "generationProgress").text()
    )
    editor.findChild(QPushButton, "resumeGeneration").click()
    assert qt_wait(editor.isEnabled)
    actions.resume.assert_called_once_with(ResumeGenerationCommand("run", "first"))
    assert selector.currentText() == "Finished · Request first"
    assert not editor.findChild(QPushButton, "resumeGeneration").isVisible()
    selector.setCurrentIndex(1)
    assert selector.currentText() == "Outstanding · Request second"
    assert editor.findChild(QPushButton, "resumeGeneration").isVisible()


def test_approved_input_is_read_only_and_disappears_on_edit_or_conflict(
    connected_editor: tuple[ArrangementEditor, Mock],
    qt_wait: Callable[[Callable[[], bool]], bool],
) -> None:
    editor, actions = connected_editor
    actions.latest.return_value = LatestArrangementView(FOLK_CHORUS)
    preview = RequestPreviewView(
        "fifth",
        "1",
        "studio",
        "song",
        "quartet",
        "Solo",
        "  Piano\nonly.  ",
        "[Verse]\nWe sing",
    )
    offer = GenerationOfferView(
        OfferKind.INSPECTION_ONLY,
        2,
        None,
        None,
        refusal="Preview only",
        preview=preview,
    )
    actions.inspect_generation.return_value = inspection(offer)
    editor.show()
    editor.open_song(SONG, "Song passage 2", "We sing with joy.")
    assert qt_wait(editor.isEnabled)
    tabs = editor.findChild(QTabWidget, "arrangementDetails")
    assert tabs.tabBar().isVisible() and tabs.isTabVisible(1)
    tabs.setCurrentIndex(1)
    request = editor.findChild(QPlainTextEdit, "requestPreview")
    assert request.isVisible() and request.isReadOnly()
    assert request.toPlainText() == (
        "Approved arrangement · fifth · revision 1\n"
        "studio · song · quartet · 2 performances\nSolo\n"
        "Offline preview only. Nothing submitted or reserved.\n\n"
        "Prompt\n  Piano\nonly.  \n\nLyrics\n[Verse]\nWe sing"
    )
    assert not editor.findChild(QPushButton, "generateTake").isEnabled()
    assert not any(
        label.isVisible() and "Offline speech" in label.text()
        for label in editor.findChildren(QLabel)
    )
    editor.findChild(QPlainTextEdit, "promptDirection").setPlainText("New direction")
    assert not tabs.isTabVisible(1) and not request.toPlainText()
    assert not tabs.tabBar().isVisible()
    actions.inspect_generation.return_value = inspection(
        GenerationOfferView(
            OfferKind.UNAVAILABLE, 0, None, None, refusal="Unsupported <voice>"
        )
    )
    editor.open_song(SONG, "Song passage 2", "We sing with joy.")
    assert qt_wait(editor.isEnabled)
    assert not tabs.isTabVisible(1)
    message = editor.findChild(QLabel, "generationOffer")
    assert message.isVisible() and "Unsupported <voice>" in message.text()
    assert message.wordWrap()


def test_a_single_performance_preview_can_omit_model_and_prompt(
    connected_editor: tuple[ArrangementEditor, Mock],
    qt_wait: Callable[[Callable[[], bool]], bool],
) -> None:
    editor, actions = connected_editor
    actions.latest.return_value = LatestArrangementView(FOLK_CHORUS)
    actions.inspect_generation.return_value = inspection(
        GenerationOfferView(
            OfferKind.INSPECTION_ONLY,
            1,
            None,
            AllowanceView(2, 0, 0, 0, 0, 0),
            refusal="Preview only",
            preview=RequestPreviewView(
                "fifth", "1", "studio", "voice", None, "Solo", None, "We sing"
            ),
        )
    )
    editor.open_song(SONG, "Song passage 2", "We sing with joy.")
    assert qt_wait(editor.isEnabled)
    text = editor.findChild(QPlainTextEdit, "requestPreview").toPlainText()
    assert "studio · voice · 1 performance\nSolo" in text
    assert "None" not in text and "Prompt" not in text
    assert text.endswith("Lyrics\nWe sing")
    assert not editor.findChild(QPushButton, "generateTake").isEnabled()


def test_the_largest_cap_in_cents_displays_without_overflow_in_billionths(
    song_editor: SongEditor,
) -> None:
    song_editor.open(JAZZ_CHORUS)
    editor = song_editor.editor
    editor.findChild(QSpinBox, "runCapCents").setValue(2_147_483_647)
    message = editor.findChild(QLabel, "generationOffer")
    assert "$21474836.47 cap" in message.text()
    assert "$21474836.47 available" in message.text()


def test_an_unsubmitted_cap_and_inspection_do_not_follow_the_next_song(
    song_editor: SongEditor,
) -> None:
    song_editor.offer = Offer(
        "quoted", 2, 90_000_000, None, preview=PREVIEW, confirmation="first"
    )
    song_editor.open(JAZZ_CHORUS)
    editor = song_editor.editor
    tabs = editor.findChild(QTabWidget, "arrangementDetails")
    cap = editor.findChild(QSpinBox, "runCapCents")
    button = editor.findChild(QPushButton, "generateTake")
    tabs.setCurrentWidget(editor.findChild(QPlainTextEdit, "requestPreview"))
    cap.setValue(125)
    assert button.isEnabled()

    song_editor.offer = replace(song_editor.offer, confirmation="second")
    editor.open_song(NEXT_SONG, "Song passage 3", "Remember.")
    _, loaded, _ = song_editor.gateway.latest.call_args.args
    loaded(SHARED_REFRAIN)
    assert tabs.currentWidget() is song_editor.description
    assert cap.value() == 0
    assert not button.isEnabled()


def test_authorizing_a_quote_keeps_the_initial_limits_and_requires_review_on_change(
    connected_editor: tuple[ArrangementEditor, Mock],
    qt_wait: Callable[[Callable[[], bool]], bool],
) -> None:
    editor, actions = connected_editor
    actions.latest.return_value = LatestArrangementView(FOLK_CHORUS)
    preview = RequestPreviewView(
        "fifth",
        "1",
        "studio",
        "song",
        "quartet",
        "Solo",
        "Quiet acoustic guitar",
        "We sing with joy.",
    )
    first = GenerationOfferView(
        OfferKind.QUOTED, 2, 90_000_000, None, preview=preview, confirmation="pair"
    )
    actions.inspect_generation.side_effect = [
        inspection(first),
        inspection(replace(first, price_billionths=95_000_000, confirmation="revised")),
    ]
    actions.generate.side_effect = ValueError("Request or price changed.")
    editor.show()
    editor.open_song(SONG, "Song passage 2", "We sing with joy.")
    assert qt_wait(editor.isEnabled)
    tabs = editor.findChild(QTabWidget, "arrangementDetails")
    button = editor.findChild(QPushButton, "generateTake")
    cap = editor.findChild(QSpinBox, "runCapCents")
    assert cap.isVisible() and cap.isEnabled() and cap.value() == 0
    cap.setValue(125)
    assert not button.isEnabled()
    message = editor.findChild(QLabel, "generationOffer")
    assert "Open Request preview" in message.text()
    tabs.setCurrentIndex(1)
    assert (
        "Review before authorizing"
        in editor.findChild(QPlainTextEdit, "requestPreview").toPlainText()
    )
    assert (
        button.isEnabled() and button.text() == "Authorize 2 performances · up to $0.09"
    )
    tabs.setCurrentIndex(0)
    assert not button.isEnabled()
    tabs.setCurrentIndex(1)
    button.click()
    assert qt_wait(editor.isEnabled)
    command = actions.generate.call_args.args[0]
    assert command.confirmation == "pair" and command.budget == USD(1_250_000_000)
    assert command.song == SONG and command.approval == ArrangementRevision(
        "fifth", "1"
    )
    assert tabs.currentIndex() == 0 and not button.isEnabled()
    assert cap.value() == 125 and "$0.095 maximum" in message.text()


def test_the_objective_tab_keeps_manual_controls_separate(
    song_editor: SongEditor,
) -> None:
    song_editor.editor.show()
    song_editor.open(JAZZ_CHORUS)
    tabs = song_editor.editor.findChild(QTabWidget, "arrangementDetails")
    assert tabs.isTabVisible(2)
    tabs.setCurrentIndex(2)
    song_editor.gateway.inspect_objective.call_args.args[1](
        ObjectiveInspection(Generator("local", "speech", None), None)
    )
    manual = song_editor.editor.findChild(QPushButton, "generateTake")
    assert not manual.isVisible()
    count = song_editor.editor.findChild(QSpinBox, "objectiveCount")
    review = song_editor.editor.findChild(QCheckBox, "objectiveReview")
    save = song_editor.editor.findChild(QPushButton, "saveObjective")
    assert count.minimum() == count.value() == 1
    assert not review.isChecked()
    assert save.text() == "Save objective"
    status = song_editor.editor.findChild(QLabel, "objectiveStatus")
    assert status.wordWrap() and "reserves no funds or attempts" in status.text()
    count.setValue(2_147_483_647)
    assert count.value() == 2_147_483_647
    count.setValue(5)
    review.click()
    save.click()
    song, draft, saved, _ = song_editor.gateway.save_objective.call_args.args
    assert song == SONG and draft.count == 5 and draft.automatic_review
    saved(ObjectiveInspection(draft.generator, draft))
    assert not save.isEnabled()
    count.setValue(6)
    assert save.isEnabled()
    tabs.setCurrentIndex(0)
    assert manual.isVisible()
    assert not song_editor.editor.findChild(QLabel, "generationStatus").isVisible()
    assert not song_editor.editor.findChild(QCheckBox, "automaticReview").isChecked()


def test_a_close_waits_for_the_objective_save(song_editor: SongEditor) -> None:
    song_editor.editor.show()
    song_editor.open(JAZZ_CHORUS)
    tabs = song_editor.editor.findChild(QTabWidget, "arrangementDetails")
    tabs.setCurrentIndex(2)
    song_editor.gateway.inspect_objective.call_args.args[1](
        ObjectiveInspection(Generator("local", "speech", None), None)
    )
    song_editor.editor.findChild(QPushButton, "saveObjective").click()
    _, draft, saved, _ = song_editor.gateway.save_objective.call_args.args
    assert not song_editor.editor.close()
    assert song_editor.editor.isVisible()
    saved(ObjectiveInspection(draft.generator, draft))
    assert not song_editor.editor.isVisible()


def test_the_batch_displays_the_exact_request_and_warns_before_superseding(
    song_editor: SongEditor,
) -> None:
    editor = song_editor.editor
    editor.show()
    song_editor.open(JAZZ_CHORUS)
    tabs = editor.findChild(QTabWidget, "arrangementDetails")
    tabs.setCurrentIndex(2)
    batch = Batch("fifth", "3", Generator("studio", "song", None), 2, True)
    request = replace(PREVIEW, prompt="Keep\u00a0the pulse.")
    offer = Offer("quoted", 1, 0, None, preview=request, confirmation="quoted")
    inspection = ObjectiveInspection(
        batch.generator, batch, BatchOffer("saved", 0, 0, 2, False, offer)
    )
    song_editor.gateway.inspect_objective.call_args.args[1](inspection)
    preview = editor.findChild(QPlainTextEdit, "batchPreview")
    assert preview.isVisible() and preview.isReadOnly()
    assert "Request lyrics" in preview.toPlainText()
    assert "Keep\u00a0the pulse." in preview.document().toRawText()
    status = editor.findChild(QLabel, "objectiveStatus")
    action = editor.findChild(QPushButton, "commissionRequest")
    assert action.isEnabled() and "Delegate" in action.text()
    assert "replaces" not in status.text()
    preview.selectAll()
    editor.findChild(QSpinBox, "objectiveCount").setValue(3)
    assert "replaces" in status.text() and not action.isEnabled()
    assert preview.textCursor().hasSelection()
    tabs.setCurrentIndex(0)
    tabs.setCurrentIndex(2)
    song_editor.gateway.inspect_objective.call_args.args[1](
        ObjectiveInspection(batch.generator, None)
    )
    assert not preview.isVisible() and not preview.toPlainText()
    assert not action.isVisible()


def test_interventions_apply_to_the_saved_batch_and_stop_allows_a_fresh_intention(
    song_editor: SongEditor,
) -> None:
    editor = song_editor.editor
    editor.show()
    song_editor.open(JAZZ_CHORUS)
    editor.findChild(QTabWidget, "arrangementDetails").setCurrentIndex(2)
    draft = Batch("fifth", "3", Generator("studio", "song", None), 2, True)
    offer = Offer("free", 1, 0, None)
    active = BatchOffer("original", 1, 0, 1, True, offer, ("pause", "stop"))
    song_editor.gateway.inspect_objective.call_args.args[1](
        ObjectiveInspection(draft.generator, draft, active)
    )
    pause = editor.findChild(QPushButton, "pauseBatch")
    resume = editor.findChild(QPushButton, "resumeBatch")
    stop = editor.findChild(QPushButton, "stopBatch")
    save = editor.findChild(QPushButton, "saveObjective")
    status = editor.findChild(QLabel, "objectiveStatus")
    assert not save.isEnabled() and not resume.isVisible()
    assert pause.isVisible() and stop.isVisible() and "permanently" in stop.text()
    pause.click()
    _, key, action, saved, _ = song_editor.gateway.intervene.call_args.args
    assert (key, action) == ("original", "pause")
    paused = replace(
        active,
        interventions=("resume", "stop"),
        offer=replace(offer, refusal="Batch paused."),
    )
    saved(paused)
    assert not pause.isVisible() and resume.isVisible() and stop.isVisible()
    assert not save.isEnabled() and "Existing work continues" in status.text()
    resume.click()
    _, key, action, saved, _ = song_editor.gateway.intervene.call_args.args
    assert (key, action) == ("original", "resume")
    saved(active)
    stop.click()
    _, key, action, saved, _ = song_editor.gateway.intervene.call_args.args
    assert (key, action) == ("original", "stop")
    saved(
        replace(
            active,
            closed=True,
            interventions=(),
            offer=replace(offer, refusal="Batch stopped permanently."),
        )
    )
    assert not any(button.isVisible() for button in (pause, resume, stop))
    assert save.isEnabled() and save.text() == "Save new objective"
    assert "starts no work" in status.text()
    save.click()
    assert song_editor.gateway.save_objective.call_args.args[1] == draft
    song_editor.gateway.commission_next.assert_not_called()
