"""Browse source passages in the desktop workspace."""

from collections.abc import Callable
from typing import NamedTuple

from PySide6.QtCore import Qt
from PySide6.QtGui import QCloseEvent
from PySide6.QtWidgets import (
    QHBoxLayout,
    QInputDialog,
    QLabel,
    QListWidget,
    QListWidgetItem,
    QPlainTextEdit,
    QPushButton,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from bible_music.app.passage_planning.commands import DeletePassagePlanCommand
from bible_music.app.passage_planning.errors import (
    OutstandingGeneration,
    PassagePlanNotFound,
    PassageStorageError,
)
from bible_music.app.passage_planning.ports.inbound import (
    DeletePassagePlanPort,
    ListPassagesPort,
    PreviewPassagePlanDeletionPort,
)
from bible_music.app.passage_planning.queries import (
    ListPassagesQuery,
    PreviewPassagePlanDeletionQuery,
)
from bible_music.app.passage_planning.views import (
    SavedPassageView,
    SavedSongPassageView,
)
from bible_music.app.take_review.commands import SetRecordingLimitCommand
from bible_music.app.take_review.errors import TakeReviewStorageError
from bible_music.app.take_review.ports.inbound import (
    GetRecordingStoragePort,
    SetRecordingLimitPort,
)
from bible_music.app.take_review.queries import GetRecordingStorageQuery
from bible_music.app.take_review.views import RecordingStorageView
from bible_music.domain.scripture import (
    PassagePlanRevision,
    ScriptureRange,
    SongPassage,
)

from .arrangement_gateway import present_operation
from .arrangement_presenter import ArrangementPresenter
from .arranging import ArrangementEditor
from .passage_planner import PassagePlanner
from .production_deletion import confirm_deletion, deletion_description
from .settings import SettingsActions, SettingsDialog
from .take_review import TakeReviewWindow
from .workspace_recovery import WorkspaceRecovery
from .workspace_reviews import WorkspaceReviews


class PassagePlanDeletionActions(NamedTuple):
    preview: PreviewPassagePlanDeletionPort
    delete: DeletePassagePlanPort


class _SongPassageItem(NamedTuple):
    song_passage: SongPassage
    text: str


class PassagesWindow(QWidget):
    def __init__(
        self,
        list_passages: ListPassagesPort,
        new_passage: PassagePlanner,
        *,
        open_existing_takes: Callable[[frozenset[SongPassage]], TakeReviewWindow],
        open_song_passage: Callable[[SongPassage], TakeReviewWindow],
        recording_storage: GetRecordingStoragePort,
        set_recording_limit: SetRecordingLimitPort,
        deletion: PassagePlanDeletionActions,
        arranging: ArrangementPresenter[SongPassage],
        settings: SettingsActions,
        reviews: WorkspaceReviews,
        recovery: WorkspaceRecovery | None = None,
    ) -> None:
        super().__init__()
        self._list_passages = list_passages
        self._existing_takes_review = open_existing_takes
        self._song_passage_review = open_song_passage
        self._get_recording_storage = recording_storage
        self._set_recording_limit = set_recording_limit
        self._deletion = deletion
        self._recording_storage: RecordingStorageView | None = None
        self._review: TakeReviewWindow | None = None
        self._closing = False
        self._passages: dict[PassagePlanRevision, SavedPassageView] = {}
        self._selected: SavedPassageView | None = None
        self.setWindowTitle("Bible Music")
        layout = QVBoxLayout(self)
        self._pages = QStackedWidget()
        layout.addWidget(self._pages)
        self._add_recording_storage(layout)
        self._status = QLabel()
        self._status.setObjectName("passagesStatus")
        self._status.setTextFormat(Qt.TextFormat.PlainText)
        self._status.setWordWrap(True)
        self._status.hide()
        layout.addWidget(self._status)
        self._settings = SettingsDialog(settings, self)
        self._planner = new_passage
        self._home = self._make_home(new_passage)
        self._detail = self._make_detail()
        self._arrangement = ArrangementEditor(arranging)
        subscription = arranging.recorded.subscribe(self._takes_recorded)
        self.destroyed.connect(subscription.dispose)
        self._reviews = reviews
        self._add_review_status(layout)
        reviews.drained.connect(self.close)
        reviews.wake()
        self._recovery = recovery
        if recovery:
            recovery.drained.connect(self.close)
            recovery.problem.connect(self._show_error)
            updates = recovery.updates.subscribe(
                lambda progress: arranging.recovered(present_operation(progress))
            )
            self.destroyed.connect(updates.dispose)
            recovery.wake()
        self._arrangement.back.connect(
            lambda: self._pages.setCurrentWidget(self._detail)
        )
        for page in (self._home, self._detail, new_passage, self._arrangement):
            self._pages.addWidget(page)
        new_passage.cancelled.connect(self.show_home)
        new_passage.saved.connect(self._show_source)
        self.show_home()
        self.resize(self.sizeHint().boundedTo(self.screen().availableGeometry().size()))

    def _add_review_status(self, layout: QVBoxLayout) -> None:
        label = QLabel()
        label.setObjectName("automaticReviewStatus")
        label.setTextFormat(Qt.TextFormat.PlainText)
        label.setWordWrap(True)
        label.hide()
        layout.addWidget(label)
        self._reviews.status.connect(label.setText)
        self._reviews.status.connect(lambda message: label.setVisible(bool(message)))

    def _make_home(self, new_passage_page: PassagePlanner) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)
        actions = QHBoxLayout()
        layout.addLayout(actions)
        heading = QLabel("Passages")
        heading.setObjectName("passagesHeading")
        actions.addWidget(heading)
        actions.addStretch()
        settings = _button("Settings…", "settings")
        settings.clicked.connect(self._settings.open)
        actions.addWidget(settings)
        new_passage = _button("New passage", "newPassage")
        new_passage.clicked.connect(lambda: self._start_plan(new_passage_page))
        actions.addWidget(new_passage)
        self._sources = _list("sourcePassages", "Source passages")
        self._sources.itemActivated.connect(self._open_source)
        layout.addWidget(self._sources)
        self._empty = QLabel("No saved source passages yet.")
        layout.addWidget(self._empty)
        actions = QHBoxLayout()
        layout.addLayout(actions)
        existing = _button("Existing takes", "existingTakes")
        existing.clicked.connect(self._open_existing_takes)
        actions.addWidget(existing)
        actions.addStretch()
        self._open_source_button = _button("Open passage", "openSourcePassage")
        self._open_source_button.clicked.connect(self._open_source)
        self._sources.currentItemChanged.connect(self._enable_open_source)
        actions.addWidget(self._open_source_button)
        return page

    def _make_detail(self) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)
        actions = QHBoxLayout()
        layout.addLayout(actions)
        back = _button("Back to Passages", "backToPassages")
        back.clicked.connect(self.show_home)
        actions.addWidget(back)
        actions.addStretch()
        self._delete_plan_button = _button("Delete passage plan…", "deletePassagePlan")
        self._delete_plan_button.clicked.connect(self._delete_passage_plan)
        actions.addWidget(self._delete_plan_button)
        self._source_heading = QLabel()
        self._source_heading.setTextFormat(Qt.TextFormat.PlainText)
        layout.addWidget(self._source_heading)
        self._source_recording_usage = QLabel()
        self._source_recording_usage.setObjectName("passageRecordingUsage")
        layout.addWidget(self._source_recording_usage)
        self._songs = _list("songPassages", "Song passages")
        self._songs.itemActivated.connect(self._open_song)
        layout.addWidget(self._songs)
        self._song_text = QPlainTextEdit()
        self._song_text.setObjectName("songPassageText")
        self._song_text.setAccessibleName("Song passage text")
        self._song_text.setReadOnly(True)
        layout.addWidget(self._song_text)
        song_actions = QHBoxLayout()
        layout.addLayout(song_actions)
        song_actions.addStretch()
        arrange = _button("Arrange song passage", "arrangeSongPassage")
        arrange.clicked.connect(self._arrange_song)
        song_actions.addWidget(arrange)
        self._songs.currentItemChanged.connect(
            lambda item: arrange.setEnabled(bool(item))
        )
        read = _button("Open song passage", "openSongPassage")
        read.clicked.connect(self._open_song)
        song_actions.addWidget(read)
        self._songs.currentItemChanged.connect(lambda item: read.setEnabled(bool(item)))
        self._songs.currentItemChanged.connect(self._show_song_text)
        return page

    def show_home(self) -> None:
        self._refresh_passages()
        self._pages.setCurrentWidget(self._home)

    def _start_plan(self, page: PassagePlanner) -> None:
        self._pages.setCurrentWidget(page)
        page.reset()

    def _refresh_passages(self) -> None:
        self._refresh_recording_storage()
        try:
            passages = self._list_passages(ListPassagesQuery()).passages
        except PassageStorageError as error:
            self._status.setText(str(error))
            self._status.show()
            self._empty.hide()
            return
        self._status.hide()
        self._passages = {_plan_revision(passage): passage for passage in passages}
        self._sources.clear()
        for passage in passages:
            kept = sum(song.has_keeper for song in passage.song_passages)
            count = len(passage.song_passages)
            item = QListWidgetItem(
                f"{passage.reference} · {passage.translation}\n"
                f"Keepers selected · {kept} of {count}"
            )
            item.setData(Qt.ItemDataRole.UserRole, passage)
            self._sources.addItem(item)
        self._empty.setVisible(not self._passages)
        self._sources.setCurrentRow(0)
        self._enable_open_source(self._sources.currentItem())

    def _enable_open_source(self, item: QListWidgetItem | None) -> None:
        self._open_source_button.setEnabled(bool(item))

    def _open_source(self) -> None:
        item = self._sources.currentItem()
        if item:
            self._show_source(item.data(Qt.ItemDataRole.UserRole))

    def _show_source(self, saved: SavedPassageView, selected_row: int = 0) -> None:
        self._selected = saved
        self._source_heading.setText(f"{saved.reference} · {saved.translation}")
        self._show_passage_recording_usage(saved)
        self._songs.clear()
        for number, song in enumerate(saved.song_passages, start=1):
            keeper = " · Keeper selected" if song.has_keeper else ""
            item = QListWidgetItem(f"Song passage {number} · {song.reference}{keeper}")
            item.setData(
                Qt.ItemDataRole.UserRole,
                _SongPassageItem(_song(saved, song), song.text),
            )
            self._songs.addItem(item)
        self._songs.setCurrentRow(selected_row)
        self._pages.setCurrentWidget(self._detail)

    def _delete_passage_plan(self) -> None:
        saved = self._selected
        if saved is None:
            return
        plan = _plan_revision(saved)
        try:
            preview = self._deletion.preview(PreviewPassagePlanDeletionQuery(plan))
            if not confirm_deletion(
                self,
                f"Delete passage plan for {saved.reference}?",
                *deletion_description(preview.impact),
            ):
                return
            self._deletion.delete(DeletePassagePlanCommand(plan, preview.confirmation))
        except (PassagePlanNotFound, PassageStorageError) as error:
            self._refresh_selection()
            self._show_error(_deletion_message(saved, error))
            return
        self._selected = None
        self.show_home()

    def _show_song_text(self, item: QListWidgetItem | None) -> None:
        if item is None:
            self._song_text.clear()
        else:
            song: _SongPassageItem = item.data(Qt.ItemDataRole.UserRole)
            self._song_text.setPlainText(song.text)

    def _add_recording_storage(self, layout: QVBoxLayout) -> None:
        controls = QHBoxLayout()
        layout.addLayout(controls)
        self._workspace_recording_usage = QLabel()
        self._workspace_recording_usage.setObjectName("workspaceRecordingUsage")
        self._workspace_recording_usage.setWordWrap(True)
        controls.addWidget(self._workspace_recording_usage, stretch=1)
        limit = _button("Recording limit…", "setRecordingLimit")
        limit.clicked.connect(self._edit_recording_limit)
        controls.addWidget(limit)

    def _refresh_recording_storage(self) -> None:
        try:
            self._show_recording_storage(
                self._get_recording_storage(GetRecordingStorageQuery())
            )
        except TakeReviewStorageError as error:
            self._recording_storage = None
            self._workspace_recording_usage.setText(str(error))

    def _edit_recording_limit(self) -> None:
        limit = self._recording_storage.limit_bytes if self._recording_storage else None
        text, accepted = QInputDialog.getText(
            self,
            "Workspace recording limit",
            "Enter a limit in bytes. Leave blank for unlimited recording storage.",
            text="" if limit is None else str(limit),
        )
        if not accepted:
            return
        try:
            limit_bytes = int(text) if text.strip() else None
        except ValueError:
            self._show_error("Enter the recording limit as a whole number of bytes.")
            return
        try:
            self._show_recording_storage(
                self._set_recording_limit(SetRecordingLimitCommand(limit_bytes))
            )
            self._status.hide()
        except (ValueError, TakeReviewStorageError) as error:
            self._show_error(str(error))

    def _show_error(self, message: str) -> None:
        self._status.setText(message)
        self._status.show()

    def _show_recording_storage(self, storage: RecordingStorageView) -> None:
        self._recording_storage = storage
        measurements = [f"Recordings · {storage.used_bytes:,} bytes used"]
        if storage.limit_bytes is None:
            measurements.append("No recording limit")
        else:
            measurements.append(f"{storage.limit_bytes:,} byte limit")
            if storage.overage_bytes:
                measurements.append(f"{storage.overage_bytes:,} bytes over")
            elif storage.remaining_bytes is not None:
                measurements.append(f"{storage.remaining_bytes:,} bytes available")
        if storage.free_disk_bytes is not None:
            measurements.append(f"{storage.free_disk_bytes:,} bytes free on disk")
        self._workspace_recording_usage.setText(" · ".join(measurements))

    def _show_passage_recording_usage(self, saved: SavedPassageView) -> None:
        storage = self._recording_storage
        if storage is None:
            self._source_recording_usage.setText("Recording usage unavailable.")
            return
        used = next(
            (
                plan.used_bytes
                for plan in storage.passage_plans
                if (plan.plan_id, plan.plan_revision) == (saved.plan_id, saved.revision)
            ),
            0,
        )
        self._source_recording_usage.setText(f"Recordings · {used:,} bytes used")

    def _open_song(self) -> None:
        item = self._songs.currentItem()
        if item:
            song: _SongPassageItem = item.data(Qt.ItemDataRole.UserRole)
            self._show_review(self._song_passage_review(song.song_passage), item.text())

    def _takes_recorded(self, take_ids: tuple[str, ...]) -> None:
        if self._review is not None and self._review.isVisible():
            self._review.refresh_catalog()
        self._refresh_recording_storage()
        if self._selected is not None:
            self._show_passage_recording_usage(self._selected)

    def _arrange_song(self) -> None:
        item = self._songs.currentItem()
        song: _SongPassageItem = item.data(Qt.ItemDataRole.UserRole)
        self._arrangement.open_song(song.song_passage, item.text(), song.text)
        self._pages.setCurrentWidget(self._arrangement)

    def _open_existing_takes(self) -> None:
        planned = frozenset(
            _song(passage, song)
            for passage in self._passages.values()
            for song in passage.song_passages
        )
        self._show_review(self._existing_takes_review(planned), "Existing takes")

    def _show_review(self, review: TakeReviewWindow, title: str) -> None:
        review.setParent(self, Qt.WindowType.Window)
        review.setWindowTitle(f"Bible Music · {title}")
        review.setWindowModality(Qt.WindowModality.WindowModal)
        review.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
        review.destroyed.connect(self._review_closed)
        self._review = review
        self._reviews.saved.connect(review.review_saved)
        self._delete_plan_button.setEnabled(False)
        review.show()
        review.browse()

    def _review_closed(self) -> None:
        self._review = None
        self._delete_plan_button.setEnabled(True)
        if self._closing:
            self.close()
            return
        self._refresh_selection()

    def _refresh_selection(self) -> None:
        self._refresh_passages()
        if self._pages.currentWidget() is self._detail and self._selected is not None:
            refreshed = self._passages.get(_plan_revision(self._selected))
            if refreshed is None:
                self._selected = None
                self._pages.setCurrentWidget(self._home)
            else:
                self._show_source(refreshed, self._songs.currentRow())

    def closeEvent(self, event: QCloseEvent) -> None:
        self._closing = True
        reviews_done = self._reviews.request_close()
        recovery_done = self._recovery is None or self._recovery.request_close()
        if not reviews_done or not recovery_done:
            event.ignore()
        elif self._review is not None and not self._review.close():
            event.ignore()
        elif not self._planner.close() or not self._arrangement.close():
            event.ignore()
        else:
            super().closeEvent(event)


def _deletion_message(
    saved: SavedPassageView, error: PassagePlanNotFound | PassageStorageError
) -> str:
    if isinstance(error, OutstandingGeneration):
        for number, song in enumerate(saved.song_passages, start=1):
            if song.start == error.source_start:
                return (
                    f"{error} Select Song passage {number}, open Arrange song passage "
                    "and choose Resume generation."
                )
    return str(error)


def _song(passage: SavedPassageView, song: SavedSongPassageView) -> SongPassage:
    return SongPassage(
        _plan_revision(passage),
        ScriptureRange(passage.edition_id, song.start, song.stop),
    )


def _plan_revision(passage: SavedPassageView) -> PassagePlanRevision:
    return PassagePlanRevision(passage.plan_id, passage.revision)


def _button(label: str, name: str) -> QPushButton:
    button = QPushButton(label)
    button.setObjectName(name)
    return button


def _list(name: str, accessible_name: str) -> QListWidget:
    rows = QListWidget()
    rows.setObjectName(name)
    rows.setAccessibleName(accessible_name)
    rows.setWordWrap(True)
    rows.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
    return rows
