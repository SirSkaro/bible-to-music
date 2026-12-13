"""Present the same confirmation for take and passage-plan deletion."""

from typing import NamedTuple

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QMessageBox, QWidget

from bible_music.app.take_review.ports.inbound import (
    DeleteProductionDataPort,
    PreviewProductionDeletionPort,
)
from bible_music.app.take_review.views import ProductionDeletionView


class ProductionDeletionActions(NamedTuple):
    preview: PreviewProductionDeletionPort
    delete: DeleteProductionDataPort


def deletion_description(deletion: ProductionDeletionView) -> tuple[str, str]:
    sections = (
        ("Takes", deletion.take_ids),
        (
            "Audio revisions",
            tuple(
                f"{audio.take_id} · {audio.revision}"
                for audio in deletion.audio_revisions
            ),
        ),
        (
            "Arrangements removed",
            tuple(
                f"{item.arrangement_id} · {item.revision}"
                for item in deletion.removed_arrangements
            ),
        ),
        (
            "Arrangements kept",
            tuple(
                f"{item.arrangement_id} · {item.revision}"
                for item in deletion.retained_arrangements
            ),
        ),
        (
            "Reviews",
            (
                *(f"Blind review · {review}" for review in deletion.blind_review_ids),
                *(f"Rubric review · {review}" for review in deletion.rubric_review_ids),
            ),
        ),
        ("Saved finalist lists", deletion.finalist_list_ids),
    )
    counts = (f"{label} · {len(entries)}" for label, entries in sections)
    storage = f"Estimated reusable recording space · {deletion.recording_bytes:,} bytes"
    summary = "\n".join((*counts, "", storage, "This deletion is permanent."))
    details = "\n\n".join(
        "\n".join((label, *entries)) for label, entries in sections if entries
    )
    return summary, details


def confirm_deletion(
    parent: QWidget, question: str, summary: str, details: str
) -> bool:
    confirmed = False

    def confirm() -> None:
        nonlocal confirmed
        confirmed = True

    dialog = QMessageBox(parent)
    dialog.setWindowTitle("Delete production data")
    dialog.setIcon(QMessageBox.Icon.Warning)
    dialog.setTextFormat(Qt.TextFormat.PlainText)
    dialog.setText(question)
    dialog.setInformativeText(summary)
    dialog.setDetailedText(details)
    delete = dialog.addButton(QMessageBox.StandardButton.Yes)
    delete.setText("Delete")
    delete.clicked.connect(confirm)
    cancel = dialog.addButton(QMessageBox.StandardButton.Cancel)
    dialog.setDefaultButton(cancel)
    dialog.exec()
    dialog.deleteLater()
    return confirmed
