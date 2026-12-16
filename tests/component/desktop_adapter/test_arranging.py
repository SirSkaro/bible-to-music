from collections.abc import Callable, Iterator
from dataclasses import replace
from unittest.mock import Mock

import pytest
from PySide6.QtWidgets import (
    QApplication,
    QComboBox,
    QLineEdit,
    QPlainTextEdit,
    QPushButton,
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
from bible_music.desktop_adapter.arrangement_gateway import QtArrangementGateway
from bible_music.desktop_adapter.arrangement_presenter import (
    ArrangementPresenter,
    ArrangementVm,
)
from bible_music.desktop_adapter.arranging import ArrangementEditor
from bible_music.domain.creative_direction import (
    Authority,
    Direction,
    ProducerBrief,
    Structure,
)
from bible_music.domain.scripture import (
    PassagePlanRevision,
    ScriptureRange,
    SongPassage,
)

pytestmark = [pytest.mark.component, pytest.mark.q2]

SONG = SongPassage(PassagePlanRevision("plan", "2"), ScriptureRange("edition", 4, 8))
PROPOSAL = ArrangementView(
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


type ArrangementBinding = tuple[
    ArrangementEditor, ArrangementPresenter[SongPassage], Mock
]


@pytest.fixture
def arrangement_binding(qt_app: QApplication) -> Iterator[ArrangementBinding]:
    actions = Mock()
    actions.latest.return_value = LatestArrangementView(None)
    actions.preview.return_value = PROPOSAL
    actions.approve.return_value = PROPOSAL
    gateway = QtArrangementGateway(actions.preview, actions.approve, actions.latest)
    presenter = ArrangementPresenter(gateway)
    editor = ArrangementEditor(presenter)
    gateway.setParent(editor)
    editor.show()
    try:
        yield editor, presenter, actions
    finally:
        editor.close()
        editor.deleteLater()


@pytest.fixture
def arrangement_editor(
    arrangement_binding: ArrangementBinding,
    qt_wait: Callable[[Callable[[], bool]], bool],
) -> tuple[ArrangementEditor, Mock]:
    editor, _, actions = arrangement_binding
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


def test_changing_direction_or_song_discards_unapproved_preview(
    arrangement_editor: tuple[ArrangementEditor, Mock],
    qt_wait: Callable[[Callable[[], bool]], bool],
) -> None:
    editor, actions = arrangement_editor
    genre = editor.findChild(QLineEdit, "genreDirection")
    prompt = editor.findChild(QPlainTextEdit, "promptDirection")
    structure = editor.findChild(QComboBox, "fixedStructure")
    preview = editor.findChild(QPushButton, "previewArrangement")
    approve = editor.findChild(QPushButton, "approveArrangement")
    description = editor.findChild(QPlainTextEdit, "arrangementPreview")
    editor.findChild(QComboBox, "genreAuthority").setCurrentText("Guided")
    genre.setText("folk")
    editor.findChild(QComboBox, "promptAuthority").setCurrentText("Guided")
    prompt.setPlainText("quiet")
    for edit in (
        lambda: editor.findChild(QComboBox, "genreAuthority").setCurrentText("Fixed"),
        lambda: genre.setText("Acoustic folk"),
        lambda: editor.findChild(QComboBox, "promptAuthority").setCurrentText("Fixed"),
        lambda: prompt.setPlainText("An original prompt"),
        lambda: editor.findChild(QComboBox, "structureAuthority").setCurrentText(
            "Fixed"
        ),
        lambda: structure.setCurrentText("Single terminal chorus"),
        lambda: editor.open_song(
            SongPassage(SONG.plan_revision, ScriptureRange("edition", 8, 9)),
            "Song passage 3",
            "Remember.",
        ),
    ):
        preview.click()
        assert qt_wait(editor.isEnabled)
        assert approve.isEnabled()
        edit()
        assert qt_wait(editor.isEnabled)
        assert not approve.isEnabled()
        assert "Quiet acoustic guitar" not in description.toPlainText()
    assert genre.text() == ""
    assert not genre.isEnabled()
    assert prompt.toPlainText() == ""
    assert not prompt.isEnabled()
    assert not structure.isEnabled()
    actions.approve.assert_not_called()


def test_latest_approval_restores_the_brief_and_expected_performance(
    arrangement_binding: ArrangementBinding,
    qt_wait: Callable[[Callable[[], bool]], bool],
) -> None:
    editor, presenter, actions = arrangement_binding
    actions.latest.return_value = LatestArrangementView(PROPOSAL)
    editor.open_song(SONG, "Song passage 2", "We sing with joy.")
    assert qt_wait(editor.isEnabled)
    description = editor.findChild(QPlainTextEdit, "arrangementPreview")
    assert description.toPlainText().startswith(
        "Approved arrangement · fifth · revision 1"
    )
    late_subscriber: list[ArrangementVm] = []
    with presenter.vm.subscribe(late_subscriber.append):
        assert late_subscriber[-1].description == description.toPlainText()
    assert (
        editor.findChild(QComboBox, "fixedStructure").currentText()
        == "Single terminal chorus"
    )
    assert editor.findChild(QLineEdit, "genreDirection").text() == "Acoustic folk"
    assert not editor.findChild(QPushButton, "approveArrangement").isEnabled()
    assert editor.findChild(QComboBox, "genreAuthority").currentText() == "Fixed"
    assert editor.findChild(QComboBox, "promptAuthority").currentText() == "Delegated"
    assert not editor.findChild(QPlainTextEdit, "promptDirection").isEnabled()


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
    prompt.setPlainText("  Genre: Jazz\n\u00a0 Quiet.  ")
    preview.click()
    assert qt_wait(editor.isEnabled)
    assert actions.preview.call_args.args[0].brief.prompt == Direction(
        Authority.FIXED, "  Genre: Jazz\n\u00a0 Quiet.  "
    )


def test_producer_guides_the_artist_and_authorizes_the_exact_shared_refrain(
    arrangement_editor: tuple[ArrangementEditor, Mock],
    qt_wait: Callable[[Callable[[], bool]], bool],
) -> None:
    editor, actions = arrangement_editor
    actions.latest.return_value = LatestArrangementView(
        replace(
            PROPOSAL,
            structure="Shared custom refrain",
            placements=(
                PlacementView("Verse", "Lead", "We sing with joy.", "Scripture", 4, 8),
                PlacementView(
                    "Refrain",
                    "All",
                    "Remember, remember!",
                    "Custom refrain",
                    None,
                    None,
                ),
            ),
            brief=BriefView(
                DirectionView("Guided", "Use the shared refrain"),
                DirectionView("Guided", "Acoustic"),
                DirectionView("Fixed", "  Begin\u00a0softly.\n\nBuild.  "),
                "Wide",
                "Remember, remember!",
            ),
        )
    )
    editor.open_song(SONG, "Song passage 2", "We sing with joy.")
    assert qt_wait(editor.isEnabled)
    guide = editor.findChild(QLineEdit, "structureGuidance")
    assert guide.isVisible() and guide.isEnabled()
    assert not editor.findChild(QComboBox, "fixedStructure").isVisible()
    latitude = editor.findChild(QComboBox, "creativeLatitude")
    refrain = editor.findChild(QLineEdit, "authorizedRefrain")
    preview = editor.findChild(QPushButton, "previewArrangement")
    preview.click()
    assert qt_wait(editor.isEnabled)
    brief = actions.preview.call_args.args[0].brief
    assert brief.structure == Direction(Authority.GUIDED, "Use the shared refrain")
    assert brief.genre == Direction(Authority.GUIDED, "Acoustic")
    assert brief.prompt == Direction(
        Authority.FIXED, "  Begin\u00a0softly.\n\nBuild.  "
    )
    assert brief.latitude == "Wide"
    assert brief.refrain == "Remember, remember!"
    approve = editor.findChild(QPushButton, "approveArrangement")
    for edit in (
        lambda: refrain.clear(),
        lambda: latitude.setCurrentText("Narrow"),
        lambda: guide.setText("Chorus"),
    ):
        assert approve.isEnabled()
        edit()
        assert qt_wait(editor.isEnabled)
        assert not approve.isEnabled()
        preview.click()
        assert qt_wait(editor.isEnabled)


def test_delegated_choices_leave_hidden_directions_out_of_the_brief(
    arrangement_editor: tuple[ArrangementEditor, Mock],
    qt_wait: Callable[[Callable[[], bool]], bool],
) -> None:
    editor, actions = arrangement_editor
    source = editor.findChild(QPlainTextEdit, "arrangedSongText")
    assert source.isReadOnly() and source.toPlainText() == "We sing with joy."
    authority = editor.findChild(QComboBox, "promptAuthority")
    prompt = editor.findChild(QPlainTextEdit, "promptDirection")
    authority.setCurrentText("Fixed")
    assert prompt.isEnabled()
    prompt.setPlainText("Genre: Folk")
    authority.setCurrentText("Guided")
    assert prompt.isEnabled()
    authority.setCurrentText("Delegated")
    assert not prompt.isEnabled()
    editor.findChild(QPushButton, "previewArrangement").click()
    assert qt_wait(editor.isEnabled)
    delegated = Direction(Authority.DELEGATED)
    assert actions.preview.call_args.args[0].brief == ProducerBrief(
        delegated, delegated, delegated
    )


def test_prompt_edits_keep_the_cursor_and_undo_history(
    arrangement_editor: tuple[ArrangementEditor, Mock],
) -> None:
    editor, _ = arrangement_editor
    editor.findChild(QComboBox, "promptAuthority").setCurrentText("Fixed")
    prompt = editor.findChild(QPlainTextEdit, "promptDirection")
    prompt.setPlainText("Sing softly.")
    cursor = prompt.textCursor()
    cursor.setPosition(5)
    prompt.setTextCursor(cursor)
    prompt.insertPlainText("very ")
    assert prompt.textCursor().position() == 10
    prompt.undo()
    assert prompt.toPlainText() == "Sing softly."


def test_another_song_cannot_replace_the_display_while_a_lookup_is_pending(
    arrangement_editor: tuple[ArrangementEditor, Mock],
    qt_wait: Callable[[Callable[[], bool]], bool],
) -> None:
    editor, _ = arrangement_editor
    editor.open_song(SONG, "Song passage 2", "We sing with joy.")
    editor.open_song(
        SongPassage(SONG.plan_revision, ScriptureRange("edition", 8, 9)),
        "Song passage 3",
        "Remember.",
    )
    assert qt_wait(editor.isEnabled)
    assert (
        editor.findChild(QPlainTextEdit, "arrangedSongText").toPlainText()
        == "We sing with joy."
    )
