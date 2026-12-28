"""Workspace generator preference and local provider access."""

from typing import NamedTuple

from PySide6.QtWidgets import (
    QComboBox,
    QDialog,
    QGroupBox,
    QHBoxLayout,
    QInputDialog,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from bible_music.app.settings.commands import (
    RemoveKeyCommand,
    SaveKeyCommand,
    SelectGeneratorCommand,
)
from bible_music.app.settings.errors import CredentialUnavailable, PreferenceError
from bible_music.app.settings.ports.inbound import (
    InspectKeyPort,
    InspectPreferencesPort,
    RemoveKeyPort,
    SaveKeyPort,
    SelectGeneratorPort,
)
from bible_music.app.settings.queries import InspectKeyQuery, InspectPreferencesQuery
from bible_music.app.settings.views import KeyStatusView
from bible_music.domain.generation_request import GeneratorIdentity


class ProviderKeyActions(NamedTuple):
    label: str
    notice: str
    inspect_key: InspectKeyPort
    save_key: SaveKeyPort
    remove_key: RemoveKeyPort


class SettingsActions(NamedTuple):
    inspect: InspectPreferencesPort
    select: SelectGeneratorPort
    keys: tuple[ProviderKeyActions, ...]


class SettingsDialog(QDialog):
    def __init__(self, actions: SettingsActions, parent: QWidget) -> None:
        super().__init__(parent)
        self._actions = actions
        self.setWindowTitle("Settings")
        layout = QVBoxLayout(self)
        layout.addWidget(QLabel("This workspace · Generator for new performances"))
        self._choices = QComboBox()
        self._choices.setObjectName("preferredGenerator")
        self._choices.setPlaceholderText("Select a generator")
        layout.addWidget(self._choices)
        self._message = QLabel()
        layout.addWidget(self._message)
        layout.addWidget(
            QLabel(
                "Key changes apply immediately for this OS user, even in closed workspaces."
            )
        )
        self._keys = tuple(_ProviderKey(key) for key in actions.keys)
        for panel in self._keys:
            layout.addWidget(panel)
        buttons = QHBoxLayout()
        layout.addLayout(buttons)
        buttons.addStretch()
        cancel = QPushButton("Close")
        cancel.setObjectName("cancelPreference")
        cancel.clicked.connect(self.reject)
        buttons.addWidget(cancel)
        self._save = QPushButton("Save preference")
        self._save.setObjectName("savePreference")
        self._save.clicked.connect(self._save_preference)
        buttons.addWidget(self._save)
        self._choices.currentIndexChanged.connect(self._selection_changed)

    def open(self) -> None:
        self._choices.clear()
        self._save.setEnabled(False)
        self._message.clear()
        try:
            view = self._actions.inspect(InspectPreferencesQuery())
            for index, choice in enumerate(view.choices):
                identity = GeneratorIdentity(
                    choice.provider, choice.engine, choice.model
                )
                self._choices.addItem(choice.label, identity)
                if choice.selected:
                    self._choices.setCurrentIndex(index)
        except (PreferenceError, ValueError) as error:
            self._message.setText(str(error))
        for panel in self._keys:
            panel.refresh()
        super().open()

    def _selection_changed(self, index: int) -> None:
        self._save.setEnabled(index >= 0)

    def _save_preference(self) -> None:
        try:
            self._actions.select(SelectGeneratorCommand(self._choices.currentData()))
        except (PreferenceError, ValueError) as error:
            self._message.setText(str(error))
            return
        self.accept()


class _ProviderKey(QGroupBox):
    def __init__(self, actions: ProviderKeyActions) -> None:
        super().__init__(f"{actions.label} API key")
        self._actions = actions
        layout = QVBoxLayout(self)
        notice = QLabel(actions.notice)
        notice.setWordWrap(True)
        layout.addWidget(notice)
        self._status = QLabel()
        self._status.setObjectName("credentialStatus")
        self._status.setWordWrap(True)
        layout.addWidget(self._status)
        self._key_error = QLabel()
        layout.addWidget(self._key_error)
        buttons = QHBoxLayout()
        layout.addLayout(buttons)
        self._save_key = QPushButton()
        self._save_key.setObjectName("saveKey")
        self._save_key.clicked.connect(self._enter_key)
        buttons.addWidget(self._save_key)
        self._remove_key = QPushButton("Remove key…")
        self._remove_key.setObjectName("removeKey")
        self._remove_key.clicked.connect(self._confirm_removal)
        buttons.addWidget(self._remove_key)

    def refresh(self) -> None:
        try:
            self._show_key(self._actions.inspect_key(InspectKeyQuery()))
        except CredentialUnavailable:
            self._unavailable()

    def _show_key(self, view: KeyStatusView) -> None:
        self._key_error.clear()
        self._status.setText(
            "Configured locally. Avoid switching accounts while work is pending. "
            "You could charge a different wallet or lose access to earlier jobs."
            if view.configured
            else "No key configured"
        )
        self._save_key.setText("Replace key…" if view.configured else "Save key…")
        self._save_key.setEnabled(True)
        self._remove_key.setEnabled(view.configured)

    def _unavailable(self) -> None:
        self._key_error.clear()
        self._status.setText(
            "Credential store unavailable. Unlock or restore your OS credential store, "
            "then reopen Settings to check whether a key is saved."
        )
        self._save_key.setText("Save key…")
        self._save_key.setEnabled(False)
        self._remove_key.setEnabled(False)

    def _enter_key(self) -> None:
        key, accepted = QInputDialog.getText(
            self,
            f"Save {self.title()}",
            "This replaces any saved key for all workspaces, including closed ones.\n"
            "Keep a copy in case replacement fails. Enter the new key.",
            QLineEdit.EchoMode.Password,
        )
        if accepted:
            try:
                self._show_key(self._actions.save_key(SaveKeyCommand(key)))
            except CredentialUnavailable:
                self._unavailable()
            except ValueError:
                self._key_error.setText("Enter a nonempty, single-line key.")

    def _confirm_removal(self) -> None:
        answer = QMessageBox.question(
            self,
            f"Remove {self.title()}",
            "Remove the key for all workspaces, including closed ones?",
            defaultButton=QMessageBox.StandardButton.No,
        )
        if answer == QMessageBox.StandardButton.Yes:
            try:
                self._show_key(self._actions.remove_key(RemoveKeyCommand()))
            except CredentialUnavailable:
                self._unavailable()
