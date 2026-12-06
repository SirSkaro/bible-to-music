"""Launch the offline desktop workbench with local files and SQLite."""

import argparse
from collections.abc import Sequence
from functools import partial
from pathlib import Path
from sqlite3 import Error
from typing import Optional

from PySide6.QtMultimedia import QAudioOutput, QMediaPlayer
from PySide6.QtWidgets import QApplication

from bible_music.app.take_review.commands import ListenToTakeCommand
from bible_music.app.take_review.get_imported_take import GetImportedTake
from bible_music.app.take_review.get_saved_take_review import GetSavedTakeReview
from bible_music.app.take_review.import_take import ImportTake
from bible_music.app.take_review.listen_to_take import ListenToTake
from bible_music.app.take_review.ports.outbound import BlindListener
from bible_music.app.take_review.review_take import ReviewTake
from bible_music.app.take_review.save_take_review import SaveTakeReview
from bible_music.app.take_review.views import TakeReviewView
from bible_music.desktop_adapter.playback import QtAudioPlayback
from bible_music.desktop_adapter.take_review import PreparedReplay, TakeReviewWindow
from bible_music.listener_adapter.runtime import MODEL_DIRECTORY, load_whisper
from bible_music.listener_adapter.whisper import WhisperListener
from bible_music.replay_adapter.audio_files import LocalAudioFiles
from bible_music.replay_adapter.take_replay import (
    LiveTake,
    PreparedTakeSource,
    ReplayFormatError,
    TakeReplay,
)
from bible_music.storage_adapter.sqlite import (
    UnsupportedSchemaVersion,
    connect,
    initialize_schema,
)
from bible_music.storage_adapter.take_reviews import SqliteTakeReviewStore
from bible_music.storage_adapter.takes import SqliteTakeStore


def create_review_window(
    database: Path,
    replay_path: Optional[Path] = None,
    listener: Optional[BlindListener] = None,
) -> TakeReviewWindow:
    connection = partial(connect, database)
    store = SqliteTakeReviewStore(connection)
    takes = SqliteTakeStore(connection)
    audio_files = LocalAudioFiles(takes.wav_location)
    load_replay = partial(_prepare_replay, store, audio_files)
    replay = load_replay(replay_path) if replay_path else None
    listen = None
    review_imported = None
    if listener is not None:
        listen = partial(_listen_to_take, store, audio_files, listener)
        review_imported = ListenToTake(takes, audio_files, listener, store)
    with connection() as opened:
        initialize_schema(opened)
    return TakeReviewWindow(
        load_replay,
        GetSavedTakeReview(store),
        audio_files,
        QtAudioPlayback(QMediaPlayer(), QAudioOutput()),
        replay,
        listen,
        import_take=ImportTake(PreparedTakeSource(), takes),
        get_imported_take=GetImportedTake(takes),
        review_imported_take=review_imported,
    )


def _prepare_replay(
    store: SqliteTakeReviewStore, audio_files: LocalAudioFiles, path: Path
) -> PreparedReplay:
    replay = TakeReplay(path)
    audio_files.remember(replay.query.audio_revision, replay.wav)
    return PreparedReplay(
        replay.query, ReviewTake(replay), SaveTakeReview(replay, store)
    )


def _listen_to_take(
    store: SqliteTakeReviewStore,
    audio_files: LocalAudioFiles,
    listener: BlindListener,
    path: Path,
) -> TakeReviewView:
    take = LiveTake(path)
    review = ListenToTake(take, take, listener, store)(
        ListenToTakeCommand(take.revision)
    )
    audio_files.remember(take.revision, take.wav)
    return review


def main(argv: Optional[Sequence[str]] = None) -> int:
    parser = argparse.ArgumentParser(prog="bible-music", description=__doc__)
    parser.add_argument(
        "--database", required=True, type=Path, help="local review database"
    )
    parser.add_argument("--replay", type=Path, help="prepared replay JSON")
    args = parser.parse_args(argv)

    application = QApplication(["Bible Music"])
    try:
        listener = WhisperListener(partial(load_whisper, MODEL_DIRECTORY.resolve()))
        window = create_review_window(
            args.database, replay_path=args.replay, listener=listener
        )
    except (ReplayFormatError, Error, UnsupportedSchemaVersion) as error:
        parser.error(str(error))
    window.show()
    return application.exec()
