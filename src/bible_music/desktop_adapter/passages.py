"""Browse source passages in the desktop workspace."""

from collections.abc import Callable

from PySide6.QtCore import Qt
from PySide6.QtGui import QCloseEvent
from PySide6.QtWidgets import (
    QHBoxLayout,
    QLabel,
    QListWidget,
    QListWidgetItem,
    QPushButton,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from bible_music.app.passage_planning.errors import PassageStorageError
from bible_music.app.passage_planning.ports.inbound import ListPassagesPort
from bible_music.app.passage_planning.queries import ListPassagesQuery
from bible_music.app.passage_planning.views import SavedPassageView, ScriptureRangeView
from bible_music.app.take_review.queries import BrowseTakesQuery
from bible_music.domain.scripture import (
    PassagePlanRevision,
    ScriptureRange,
    SongPassage,
)

from .passage_planner import PassagePlanner
from .take_review import TakeReviewWindow


class PassagesWindow(QWidget):
    def __init__(
        self,
        list_passages: ListPassagesPort,
        create_review: Callable[[BrowseTakesQuery], TakeReviewWindow],
        new_passage: PassagePlanner,
        edition_label: Callable[[str], str],
        range_label: Callable[[ScriptureRangeView], str],
    ) -> None:
        super().__init__()
        self._list_passages = list_passages
        self._create_review = create_review
        self._edition_label = edition_label
        self._range_label = range_label
        self._review: TakeReviewWindow | None = None
        self._closing = False
        self._passages: dict[PassagePlanRevision, SavedPassageView] = {}
        self._selected: PassagePlanRevision | None = None
        self.setWindowTitle("Bible Music")
        layout = QVBoxLayout(self)
        self._pages = QStackedWidget()
        layout.addWidget(self._pages)
        self._status = QLabel()
        self._status.setObjectName("passagesStatus")
        self._status.setTextFormat(Qt.TextFormat.PlainText)
        self._status.setWordWrap(True)
        self._status.hide()
        layout.addWidget(self._status)
        self._home = self._make_home(new_passage)
        self._detail = self._make_detail()
        for page in (self._home, self._detail, new_passage):
            self._pages.addWidget(page)
        new_passage.cancelled.connect(self.show_home)
        new_passage.saved.connect(self._show_source)
        self.show_home()
        self.resize(self.sizeHint().boundedTo(self.screen().availableGeometry().size()))

    def _make_home(self, new_passage_page: PassagePlanner) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)
        actions = QHBoxLayout()
        layout.addLayout(actions)
        heading = QLabel("Passages")
        heading.setObjectName("passagesHeading")
        actions.addWidget(heading)
        actions.addStretch()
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
        back = _button("Back to Passages", "backToPassages")
        back.clicked.connect(self.show_home)
        layout.addWidget(back, alignment=Qt.AlignmentFlag.AlignLeft)
        self._source_heading = QLabel()
        self._source_heading.setTextFormat(Qt.TextFormat.PlainText)
        layout.addWidget(self._source_heading)
        self._songs = _list("songPassages", "Song passages")
        self._songs.itemActivated.connect(self._open_song)
        layout.addWidget(self._songs)
        read = _button("Open song passage", "openSongPassage")
        read.clicked.connect(self._open_song)
        layout.addWidget(read, alignment=Qt.AlignmentFlag.AlignRight)
        self._songs.currentItemChanged.connect(lambda item: read.setEnabled(bool(item)))
        return page

    def show_home(self) -> None:
        self._refresh_passages()
        self._pages.setCurrentWidget(self._home)

    def _start_plan(self, page: PassagePlanner) -> None:
        self._pages.setCurrentWidget(page)
        page.reset()

    def _refresh_passages(self) -> None:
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
            _add_item(
                self._sources,
                f"{passage.reference} · {self._edition_label(passage.edition_id)}\n"
                f"Keepers selected · {kept} of {count}",
                passage,
            )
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
        self._selected = _plan_revision(saved)
        self._source_heading.setText(
            f"{saved.reference} · {self._edition_label(saved.edition_id)}"
        )
        self._songs.clear()
        for number, song in enumerate(saved.song_passages, start=1):
            scripture = ScriptureRangeView(saved.edition_id, song.start, song.stop)
            keeper = " · Keeper selected" if song.has_keeper else ""
            _add_item(
                self._songs,
                f"Song passage {number} · {self._range_label(scripture)}{keeper}",
                _song(saved, scripture),
            )
        self._songs.setCurrentRow(selected_row)
        self._pages.setCurrentWidget(self._detail)

    def _open_song(self) -> None:
        item = self._songs.currentItem()
        if item:
            self._open_review(
                BrowseTakesQuery(song_passage=item.data(Qt.ItemDataRole.UserRole)),
                item.text(),
            )

    def _open_existing_takes(self) -> None:
        planned = frozenset(
            _song(
                passage, ScriptureRangeView(passage.edition_id, song.start, song.stop)
            )
            for passage in self._passages.values()
            for song in passage.song_passages
        )
        self._open_review(
            BrowseTakesQuery(exclude_song_passages=planned), "Existing takes"
        )

    def _open_review(self, query: BrowseTakesQuery, title: str) -> None:
        review = self._create_review(query)
        review.setParent(self, Qt.WindowType.Window)
        review.setWindowTitle(f"Bible Music · {title}")
        review.setWindowModality(Qt.WindowModality.WindowModal)
        review.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
        review.destroyed.connect(self._review_closed)
        self._review = review
        review.show()
        review.browse()

    def _review_closed(self) -> None:
        self._review = None
        if self._closing:
            self.close()
            return
        self._refresh_passages()
        if (
            self._pages.currentWidget() is self._detail
            and self._selected in self._passages
        ):
            self._show_source(self._passages[self._selected], self._songs.currentRow())

    def closeEvent(self, event: QCloseEvent) -> None:
        self._closing = True
        if self._review is not None and not self._review.close():
            event.ignore()
        else:
            super().closeEvent(event)


def _song(passage: SavedPassageView, scripture: ScriptureRangeView) -> SongPassage:
    return SongPassage(
        _plan_revision(passage),
        ScriptureRange(scripture.edition, scripture.start, scripture.stop),
    )


def _plan_revision(passage: SavedPassageView) -> PassagePlanRevision:
    return PassagePlanRevision(passage.plan_id, passage.revision)


def _add_item(
    rows: QListWidget, label: str, value: SavedPassageView | SongPassage
) -> None:
    item = QListWidgetItem(label)
    item.setData(Qt.ItemDataRole.UserRole, value)
    rows.addItem(item)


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
