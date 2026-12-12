"""Launch the offline desktop workbench with a local SQLite workspace."""

import argparse
from collections.abc import Sequence
from functools import partial
from pathlib import Path
from sqlite3 import Error
from typing import Optional

from PySide6.QtMultimedia import QAudioOutput, QMediaPlayer
from PySide6.QtWidgets import QApplication

from bible_music.app.passage_planning.list_passages import ListPassages
from bible_music.app.passage_planning.preview_passage import PreviewPassage
from bible_music.app.passage_planning.save_passage import SavePassage
from bible_music.app.passage_planning.views import ScriptureRangeView
from bible_music.app.take_review.browse_takes import BrowseTakes
from bible_music.app.take_review.export_wav import ExportWav
from bible_music.app.take_review.get_audition_audio import GetAuditionAudio
from bible_music.app.take_review.get_saved_take_review import GetSavedTakeReview
from bible_music.app.take_review.get_take import GetTake
from bible_music.app.take_review.keeper_selection import (
    ChooseKeeper,
    ExportKeeper,
    GetFinalists,
    GetKeeperSelection,
    RecordRubricReview,
)
from bible_music.app.take_review.list_saved_take_reviews import ListSavedTakeReviews
from bible_music.app.take_review.listen_to_take import ListenToTake
from bible_music.app.take_review.ports.outbound import BlindListener
from bible_music.app.take_review.queries import BrowseTakesQuery
from bible_music.app.take_review.recording_storage import (
    GetRecordingStorage,
    SetRecordingLimit,
)
from bible_music.app.take_review.register_repair import RegisterRepair
from bible_music.app.take_review.register_take import RegisterTake
from bible_music.desktop_adapter.passage_planner import PassagePlanner
from bible_music.desktop_adapter.passages import PassagesWindow
from bible_music.desktop_adapter.playback import QtAudioPlayback
from bible_music.desktop_adapter.take_review import TakeReviewWindow
from bible_music.desktop_adapter.take_review_gateway import Keepers, QtTakeReviewGateway
from bible_music.desktop_adapter.take_review_presenter import TakeReviewPresenter
from bible_music.domain.scripture import ScriptureRange
from bible_music.listener_adapter.runtime import MODEL_DIRECTORY, load_whisper
from bible_music.listener_adapter.whisper import WhisperListener
from bible_music.scripture_adapter.web import (
    WORLD_ENGLISH_BIBLE_EDITION_ID,
    WorldEnglishBible,
)
from bible_music.storage_adapter.finalists import SqliteFinalistStore
from bible_music.storage_adapter.passages import SqlitePassageStore
from bible_music.storage_adapter.recording_storage import (
    LocalWorkspaceDiskSpace,
    SqliteRecordingStorage,
)
from bible_music.storage_adapter.sqlite import (
    UnsupportedSchemaVersion,
    connect,
    initialize_schema,
)
from bible_music.storage_adapter.take_reviews import SqliteTakeReviewStore
from bible_music.storage_adapter.takes import SqliteTakeStore
from bible_music.storage_adapter.wav_export import LocalWavExporter
from bible_music.storage_adapter.wav_import import LocalWavReader
from bible_music.storage_adapter.wavpack import WavPackCodec


def create_review_window(
    database: Path, listener: Optional[BlindListener] = None
) -> TakeReviewWindow:
    with connect(database) as opened:
        initialize_schema(opened)
    return _wire_review(database, listener, BrowseTakesQuery())


def _wire_review(
    database: Path, listener: Optional[BlindListener], browse_query: BrowseTakesQuery
) -> TakeReviewWindow:
    connection = partial(connect, database)
    store = SqliteTakeReviewStore(connection)
    takes = SqliteTakeStore(connection, WavPackCodec())
    finalists = SqliteFinalistStore(connection)
    storage = SqliteRecordingStorage(connection)
    wavs = LocalWavReader()
    export = ExportWav(takes, LocalWavExporter(database))
    listen = None
    if listener is not None:
        listen = ListenToTake(takes, takes, listener, store)
    gateway = QtTakeReviewGateway(
        get_take=GetTake(takes),
        get_saved=GetSavedTakeReview(store),
        get_audition_audio=GetAuditionAudio(takes),
        export_wav=export,
        listen_to_take=listen,
        browse_takes=BrowseTakes(takes),
        browse_query=browse_query,
        list_saved_reviews=ListSavedTakeReviews(store),
        register_take=RegisterTake(storage, takes, takes, wavs),
        register_repair=RegisterRepair(takes, takes, wavs),
        keepers=Keepers(
            record_rubric_review=RecordRubricReview(takes, store, finalists),
            choose_keeper=ChooseKeeper(takes, finalists, finalists),
            export_keeper=ExportKeeper(takes, finalists, export),
            get_keeper_selection=GetKeeperSelection(takes, finalists, finalists),
            get_finalists=GetFinalists(takes, finalists),
        ),
    )
    media = QMediaPlayer()
    output = QAudioOutput()
    playback = QtAudioPlayback(media, output)
    window = TakeReviewWindow(TakeReviewPresenter(gateway, playback))
    gateway.setParent(window)
    playback.setParent(window)
    media.setParent(playback)
    output.setParent(media)
    if browse_query.song_passage is not None:
        window.restrict_to_catalog()
    return window


def create_workspace_window(
    database: Path, listener: Optional[BlindListener] = None
) -> PassagesWindow:
    connection = partial(connect, database)
    with connection() as opened:
        initialize_schema(opened)
    store = SqlitePassageStore(connection)
    storage = SqliteRecordingStorage(connection)
    disk = LocalWorkspaceDiskSpace(database)
    scripture = WorldEnglishBible()
    editions = {WORLD_ENGLISH_BIBLE_EDITION_ID: "World English Bible · Classic"}

    def range_label(passage: ScriptureRangeView) -> str:
        scripture_range = ScriptureRange(passage.edition, passage.start, passage.stop)
        try:
            return scripture.reference_for(passage.edition, scripture_range)
        except KeyError:
            return f"Words {passage.start + 1}–{passage.stop}"

    planner = PassagePlanner(
        PreviewPassage(scripture), SavePassage(scripture, store), editions, range_label
    )
    return PassagesWindow(
        ListPassages(store),
        partial(_wire_review, database, listener),
        planner,
        lambda edition: editions.get(edition, edition),
        range_label,
        recording_storage=GetRecordingStorage(storage, disk),
        set_recording_limit=SetRecordingLimit(storage, disk),
    )


def main(argv: Optional[Sequence[str]] = None) -> int:
    parser = argparse.ArgumentParser(prog="bible-music", description=__doc__)
    parser.add_argument(
        "--database", required=True, type=Path, help="local workspace database"
    )
    args = parser.parse_args(argv)

    application = QApplication(["Bible Music"])
    try:
        listener = WhisperListener(partial(load_whisper, MODEL_DIRECTORY.resolve()))
        window = create_workspace_window(args.database, listener=listener)
    except (Error, UnsupportedSchemaVersion) as error:
        parser.error(str(error))
    window.show()
    return application.exec()
