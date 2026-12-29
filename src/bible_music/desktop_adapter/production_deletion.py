"""Present the impact of removing production data."""

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QInputDialog, QMessageBox, QWidget

from bible_music.app.take_review.views import SongPassageCleanupView
from bible_music.app.views import DeletionImpactView

from .take_review_gateway_contract import RetainedTakes


def deletion_description(deletion: DeletionImpactView) -> tuple[str, str]:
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
        ("Production objectives", deletion.objective_ids),
        ("Saved finalist lists", deletion.finalist_list_ids),
    )
    counts = (f"{label} · {len(entries)}" for label, entries in sections)
    recording_bytes = deletion.encoded_recording_bytes_to_remove
    storage = f"Estimated reusable recording space · {recording_bytes:,} bytes"
    summary = "\n".join((*counts, "", storage, "This deletion is permanent."))
    details = "\n\n".join(
        "\n".join((label, *entries)) for label, entries in sections if entries
    )
    return summary, details


def cleanup_description(cleanup: SongPassageCleanupView) -> tuple[str, str]:
    summary, details = deletion_description(cleanup.deletion)
    keeper = f"Keeper retained · {cleanup.keeper.take_id} · {cleanup.keeper.revision}"
    if cleanup.replaces_saved_shortlist:
        keeper += "\nThe saved shortlist will be replaced with a list containing only the keeper."
    kept = "\n".join(
        ("Takes kept with all audio revisions", *cleanup.retained_take_ids)
    )
    return f"{keeper}\n\n{summary}", f"{kept}\n\n{details}"


def choose_retained_takes(parent: QWidget) -> RetainedTakes | None:
    choice, accepted = QInputDialog.getItem(
        parent,
        "Clean up song passage",
        "Which takes do you want to keep?",
        [option.value for option in RetainedTakes],
        editable=False,
    )
    return RetainedTakes(choice) if accepted else None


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
