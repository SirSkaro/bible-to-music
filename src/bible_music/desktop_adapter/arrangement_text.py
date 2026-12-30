"""Preserve verbatim prompts and selections across updates to the song editor."""

from PySide6.QtWidgets import QPlainTextEdit


def raw_text(editor: QPlainTextEdit) -> str:
    # Qt's toPlainText converts nonbreaking spaces inside a fixed prompt.
    return editor.document().toRawText().replace("\u2029", "\n")


def show_text(editor: QPlainTextEdit, text: str) -> None:
    if raw_text(editor) != text:
        editor.setPlainText(text)
