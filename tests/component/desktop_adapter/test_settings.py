from collections.abc import Iterator
from secrets import token_hex
from unittest.mock import Mock, patch

import pytest
from PySide6.QtCore import QTimer
from PySide6.QtWidgets import (
    QApplication,
    QComboBox,
    QInputDialog,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QWidget,
)

from bible_music.app.settings.commands import (
    RemoveKeyCommand,
    SaveKeyCommand,
    SelectGeneratorCommand,
)
from bible_music.app.settings.errors import CredentialUnavailable, PreferenceError
from bible_music.app.settings.views import (
    GeneratorChoiceView,
    KeyStatusView,
    PreferencesView,
)
from bible_music.desktop_adapter.settings import (
    ProviderKeyActions,
    SettingsActions,
    SettingsDialog,
)
from bible_music.domain.generation_request import GeneratorIdentity

pytestmark = [pytest.mark.component, pytest.mark.q2]


@pytest.fixture
def settings(qt_app: QApplication) -> Iterator[tuple[SettingsDialog, Mock]]:
    parent = QWidget()
    actions = Mock(spec=[*SettingsActions._fields, *ProviderKeyActions._fields])
    actions.inspect.return_value = PreferencesView(
        (
            GeneratorChoiceView("Speech", "apple", "macOS speech", None, True),
            GeneratorChoiceView("O2", "mureka", "song", "mureka-o2", False),
        )
    )
    actions.inspect_key.return_value = KeyStatusView(False)
    key = ProviderKeyActions(
        "Mureka",
        "Preview only",
        actions.inspect_key,
        actions.save_key,
        actions.remove_key,
    )
    dialog = SettingsDialog(
        SettingsActions(actions.inspect, actions.select, (key,)), parent
    )
    dialog.open()
    try:
        yield dialog, actions
    finally:
        dialog.close()
        parent.deleteLater()


def test_the_producer_can_cancel_or_save_the_exact_choice(
    settings: tuple[SettingsDialog, Mock],
) -> None:
    dialog, actions = settings
    choices = dialog.findChild(QComboBox, "preferredGenerator")
    assert dialog.windowTitle() == "Settings"
    assert choices.currentText() == "Speech" and choices.count() == 2
    choices.setCurrentIndex(1)
    dialog.findChild(QPushButton, "cancelPreference").click()
    assert not dialog.isVisible()
    actions.select.assert_not_called()
    dialog.open()
    assert choices.currentText() == "Speech"
    choices.setCurrentIndex(1)
    save = dialog.findChild(QPushButton, "savePreference")
    assert save.text() == "Save preference"
    actions.select.side_effect = PreferenceError("Read only")
    save.click()
    assert dialog.isVisible()
    assert "Read only" in labels(dialog)
    actions.select.side_effect = None
    save.click()
    actions.select.assert_called_with(
        SelectGeneratorCommand(GeneratorIdentity("mureka", "song", "mureka-o2"))
    )
    assert not dialog.isVisible()


def labels(dialog: SettingsDialog) -> str:
    return " ".join(label.text() for label in dialog.findChildren(QLabel))


def test_locked_keys_leave_workspace_choices_usable(
    settings: tuple[SettingsDialog, Mock],
) -> None:
    dialog, actions = settings
    dialog.reject()
    actions.inspect_key.side_effect = CredentialUnavailable
    dialog.open()
    assert "Unlock" in labels(dialog)
    assert dialog.findChild(QLabel, "credentialStatus").wordWrap()
    assert dialog.findChild(QPushButton, "savePreference").isEnabled()
    assert not dialog.findChild(QPushButton, "saveKey").isEnabled()
    assert not dialog.findChild(QPushButton, "removeKey").isEnabled()
    dialog.reject()
    actions.inspect.side_effect = PreferenceError("Offline")
    dialog.open()
    assert not dialog.findChild(QPushButton, "savePreference").isEnabled()
    assert "Offline" in labels(dialog)


def test_key_management_is_immediate_and_never_displays_the_value(
    settings: tuple[SettingsDialog, Mock],
) -> None:
    dialog, actions = settings
    save = dialog.findChild(QPushButton, "saveKey")
    remove = dialog.findChild(QPushButton, "removeKey")
    notice = next(
        label for label in dialog.findChildren(QLabel) if label.text() == "Preview only"
    )
    assert notice.isVisible() and notice.wordWrap()
    assert "No key" in labels(dialog)
    assert save.text() == "Save key…" and save.isEnabled() and not remove.isEnabled()
    assert "even in closed workspaces" in labels(dialog)
    value = token_hex()
    with patch.object(QInputDialog, "getText") as enter:
        enter.return_value = value, False
        save.click()
        actions.save_key.assert_not_called()
        assert enter.call_args.args[3] == QLineEdit.EchoMode.Password
        assert "all workspaces" in enter.call_args.args[2]
        enter.return_value = value, True
        actions.save_key.return_value = KeyStatusView(True)
        save.click()
        actions.save_key.assert_called_once_with(SaveKeyCommand(value))
        assert save.text() == "Replace key…" and remove.isEnabled()
        assert value not in labels(dialog)
        assert "Configured locally" in labels(dialog)
    with patch.object(QMessageBox, "question") as confirm:
        confirm.return_value = QMessageBox.StandardButton.No
        remove.click()
        actions.remove_key.assert_not_called()
        assert "all workspaces" in confirm.call_args.args[2]
        confirm.return_value = QMessageBox.StandardButton.Yes
        actions.remove_key.return_value = KeyStatusView(False)
        remove.click()
        actions.remove_key.assert_called_once_with(RemoveKeyCommand())
        assert not remove.isEnabled()
        assert "No key" in labels(dialog)


def test_dismissing_removal_keeps_the_shared_key_and_defaults_to_no(
    settings: tuple[SettingsDialog, Mock],
) -> None:
    dialog, actions = settings
    dialog.reject()
    actions.inspect_key.return_value = KeyStatusView(True)
    actions.remove_key.return_value = KeyStatusView(False)
    dialog.open()
    buttons: list[QMessageBox.StandardButton] = []

    def dismiss() -> None:
        prompt = dialog.findChild(QMessageBox)
        buttons.append(prompt.standardButtons())
        buttons.append(prompt.standardButton(prompt.defaultButton()))
        prompt.reject()

    QTimer.singleShot(0, dismiss)
    dialog.findChild(QPushButton, "removeKey").click()
    assert buttons == [
        QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
        QMessageBox.StandardButton.No,
    ]
    actions.remove_key.assert_not_called()
    assert "Configured locally" in labels(dialog)


@pytest.mark.parametrize("operation", ["saveKey", "removeKey"])
def test_lost_store_access_during_a_change_clears_stale_status(
    settings: tuple[SettingsDialog, Mock], operation: str
) -> None:
    dialog, actions = settings
    dialog.reject()
    actions.inspect_key.return_value = KeyStatusView(True)
    dialog.open()
    actions.save_key.side_effect = CredentialUnavailable
    actions.remove_key.side_effect = CredentialUnavailable
    with (
        patch.object(QInputDialog, "getText", return_value=(token_hex(), True)),
        patch.object(
            QMessageBox, "question", return_value=QMessageBox.StandardButton.Yes
        ),
    ):
        dialog.findChild(QPushButton, operation).click()
    assert "Configured" not in labels(dialog)
    assert "reopen Settings" in labels(dialog)
    assert not dialog.findChild(QPushButton, operation).isEnabled()


def test_reopening_keeps_the_second_choice_and_does_not_replace_an_unknown_preference(
    settings: tuple[SettingsDialog, Mock],
) -> None:
    dialog, actions = settings
    choices = dialog.findChild(QComboBox, "preferredGenerator")
    save = dialog.findChild(QPushButton, "savePreference")
    dialog.reject()
    actions.inspect.return_value = PreferencesView(
        (
            GeneratorChoiceView("Speech", "apple", "macOS speech", None, False),
            GeneratorChoiceView("O2", "mureka", "song", "mureka-o2", True),
        )
    )
    dialog.open()
    assert choices.currentText() == "O2"
    assert save.isEnabled()
    dialog.reject()
    actions.inspect.return_value = PreferencesView(
        (GeneratorChoiceView("Speech", "apple", "macOS speech", None, False),)
    )
    dialog.open()
    assert choices.currentIndex() == -1
    assert not save.isEnabled()
    choices.setCurrentIndex(0)
    assert save.isEnabled()
    choices.setCurrentIndex(-1)
    assert not save.isEnabled()


def test_invalid_key_input_keeps_the_previous_status_and_hides_diagnostics(
    settings: tuple[SettingsDialog, Mock],
) -> None:
    dialog, actions = settings
    value = token_hex()
    actions.save_key.side_effect = ValueError(value)
    with patch.object(QInputDialog, "getText", return_value=(value, True)):
        dialog.findChild(QPushButton, "saveKey").click()
    assert value not in labels(dialog)
    assert "No key" in labels(dialog)
    assert "single-line" in labels(dialog)
