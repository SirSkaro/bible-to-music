"""Launch the offline desktop workbench with a local SQLite workspace."""

import argparse
from collections.abc import Callable, Sequence
from functools import partial
from pathlib import Path
from sqlite3 import Error
from typing import Optional

from PySide6.QtMultimedia import QAudioOutput, QMediaPlayer
from PySide6.QtWidgets import QApplication

from bible_music.app.arranging.arranging import (
    ApproveArrangement,
    ArrangementPreview,
    LatestArrangement,
    PreviewArrangement,
)
from bible_music.app.generation.generation import (
    GenerateTakes,
    GeneratorSelection,
    InspectGeneration,
    ResumeGeneration,
)
from bible_music.app.generation.ports.outbound import (
    GenerationRecovery,
    QuotedSubmission,
    RequestPreparation,
)
from bible_music.app.passage_planning.delete_passage_plan import (
    DeletePassagePlan,
    PreviewPassagePlanDeletion,
)
from bible_music.app.passage_planning.list_passages import ListPassages
from bible_music.app.passage_planning.preview_passage import (
    PreviewPassage,
    ProposeSongBoundaries,
)
from bible_music.app.passage_planning.save_passage import SavePassage
from bible_music.app.settings.credentials import (
    InspectKey,
    RemoveKey,
    SaveKey,
    SupplyKey,
)
from bible_music.app.settings.preferences import (
    GeneratorPreferences,
    InspectPreferences,
    SelectGenerator,
)
from bible_music.app.take_review.browse_takes import (
    BrowseExistingTakes,
    BrowseSongPassageTakes,
)
from bible_music.app.take_review.clean_up_song_passage import (
    CleanUpSongPassage,
    PreviewSongPassageCleanup,
)
from bible_music.app.take_review.delete_take import DeleteTake, PreviewTakeDeletion
from bible_music.app.take_review.export_wav import ExportWav
from bible_music.app.take_review.get_audio_revision import GetAudioRevision
from bible_music.app.take_review.get_audition_audio import GetAuditionAudio
from bible_music.app.take_review.get_saved_take_review import GetSavedTakeReview
from bible_music.app.take_review.get_take import GetTake
from bible_music.app.take_review.keeper_selection import (
    ChooseKeeper,
    ExportKeeper,
    GetFinalists,
    GetKeeperSelection,
)
from bible_music.app.take_review.list_saved_take_reviews import ListSavedTakeReviews
from bible_music.app.take_review.listen_to_take import ListenToTake
from bible_music.app.take_review.ports.outbound import BlindListener
from bible_music.app.take_review.queries import (
    BrowseExistingTakesQuery,
    BrowseSongPassageTakesQuery,
)
from bible_music.app.take_review.record_rubric_review import RecordRubricReview
from bible_music.app.take_review.recording_storage import (
    GetRecordingStorage,
    SetRecordingLimit,
)
from bible_music.app.take_review.register_repair import RegisterRepair
from bible_music.app.take_review.views import BrowseTakesView
from bible_music.artist_adapter.boundaries import OfflineBoundaryArtist
from bible_music.artist_adapter.vocals import OfflineVocalArtist
from bible_music.credential_adapter.credentials import SystemCredentials, system_keyring
from bible_music.desktop_adapter.arrangement_gateway import QtArrangementGateway
from bible_music.desktop_adapter.arrangement_presenter import ArrangementPresenter
from bible_music.desktop_adapter.passage_gateway import QtPassageGateway
from bible_music.desktop_adapter.passage_planner import PassagePlanner
from bible_music.desktop_adapter.passage_presenter import PassagePresenter
from bible_music.desktop_adapter.passages import (
    PassagePlanDeletionActions,
    PassagesWindow,
)
from bible_music.desktop_adapter.playback import QtAudioPlayback
from bible_music.desktop_adapter.settings import SettingsActions
from bible_music.desktop_adapter.take_review import TakeReviewWindow
from bible_music.desktop_adapter.take_review_gateway import (
    Keepers,
    QtTakeReviewGateway,
    TakeDeletionActions,
)
from bible_music.desktop_adapter.take_review_presenter import TakeReviewPresenter
from bible_music.domain.generation_request import GeneratorIdentity
from bible_music.domain.offline_artist import OfflineArtist
from bible_music.domain.scripture import SongPassage
from bible_music.domain.scripture_parsing import GreedyScriptureParser
from bible_music.generation_adapter.fal import FalPreparation
from bible_music.generation_adapter.fal_generation import FalRecovery, FalSubmission
from bible_music.generation_adapter.fal_http import FalService
from bible_music.generation_adapter.mureka import MurekaPreparation
from bible_music.generation_adapter.mureka_generation import (
    MurekaRecovery,
    MurekaSubmission,
)
from bible_music.generation_adapter.mureka_http import MurekaService
from bible_music.generation_adapter.speech import SpokenPerformance, speak
from bible_music.generation_adapter.wavespeed import WaveSpeedPreparation
from bible_music.generation_adapter.wavespeed_generation import (
    WaveSpeedRecovery,
    WaveSpeedSubmission,
)
from bible_music.generation_adapter.wavespeed_http import WaveSpeedService
from bible_music.listener_adapter.runtime import MODEL_DIRECTORY, load_whisper
from bible_music.listener_adapter.whisper import WhisperListener
from bible_music.scripture_adapter.catalog import ScriptureReferenceIndex
from bible_music.storage_adapter.arrangements import SqliteArrangementStore
from bible_music.storage_adapter.finalists import SqliteFinalistStore
from bible_music.storage_adapter.passages import SqlitePassageStore
from bible_music.storage_adapter.preferences import SqlitePreferences
from bible_music.storage_adapter.production_deletion import SqliteProductionDeletion
from bible_music.storage_adapter.production_runs import SqliteProductionRuns
from bible_music.storage_adapter.recording_storage import (
    LocalWorkspaceDiskSpace,
    SqliteRecordingStorage,
)
from bible_music.storage_adapter.rubric_reviews import SqliteRubricReviewStore
from bible_music.storage_adapter.sqlite import (
    UnsupportedSchemaVersion,
    connect,
    initialize_schema,
)
from bible_music.storage_adapter.take_reviews import SqliteTakeReviewStore
from bible_music.storage_adapter.takes import SqliteTakeStore
from bible_music.storage_adapter.wav_export import LocalWavExporter
from bible_music.storage_adapter.wav_import import LocalRepairWavReader
from bible_music.storage_adapter.wavpack import WavPackCodec


def create_review_window(
    database: Path, listener: Optional[BlindListener] = None
) -> TakeReviewWindow:
    with connect(database) as opened:
        initialize_schema(opened)
    return _wire_existing_takes(database, listener, frozenset())


def _wire_existing_takes(
    database: Path,
    listener: Optional[BlindListener],
    saved_song_passages: frozenset[SongPassage],
) -> TakeReviewWindow:
    takes = SqliteTakeStore(partial(connect, database), WavPackCodec())
    browse = partial(
        BrowseExistingTakes(takes), BrowseExistingTakesQuery(saved_song_passages)
    )
    return _wire_review(database, listener, takes, browse)


def _wire_song_passage(
    database: Path, listener: Optional[BlindListener], song_passage: SongPassage
) -> TakeReviewWindow:
    takes = SqliteTakeStore(partial(connect, database), WavPackCodec())
    browse = partial(
        BrowseSongPassageTakes(takes), BrowseSongPassageTakesQuery(song_passage)
    )
    window = _wire_review(database, listener, takes, browse)
    window.restrict_to_catalog()
    return window


def _wire_review(
    database: Path,
    listener: Optional[BlindListener],
    takes: SqliteTakeStore,
    browse_takes: Callable[[], BrowseTakesView],
) -> TakeReviewWindow:
    connection = partial(connect, database)
    store = SqliteTakeReviewStore(connection)
    finalists = SqliteFinalistStore(connection)
    reviews = SqliteRubricReviewStore(connection)
    deletion = SqliteProductionDeletion(connection)
    export = ExportWav(takes, LocalWavExporter(database))
    listen = None
    if listener is not None:
        listen = ListenToTake(takes, takes, listener, store)
    gateway = QtTakeReviewGateway(
        get_take=GetTake(takes),
        get_audio_revision=GetAudioRevision(takes),
        get_saved=GetSavedTakeReview(store),
        get_audition_audio=GetAuditionAudio(takes),
        export_wav=export,
        listen_to_take=listen,
        browse_takes=browse_takes,
        list_saved_reviews=ListSavedTakeReviews(store),
        register_repair=RegisterRepair(takes, takes, LocalRepairWavReader()),
        deletion=TakeDeletionActions(
            PreviewTakeDeletion(deletion), DeleteTake(deletion)
        ),
        keepers=Keepers(
            record_rubric_review=RecordRubricReview(takes, store, reviews),
            choose_keeper=ChooseKeeper(reviews, finalists),
            export_keeper=ExportKeeper(finalists, export),
            get_keeper_selection=GetKeeperSelection(reviews, finalists),
            get_finalists=GetFinalists(reviews),
            preview_cleanup=PreviewSongPassageCleanup(deletion),
            clean_up=CleanUpSongPassage(deletion),
        ),
    )
    media = QMediaPlayer()
    output = QAudioOutput()
    playback = QtAudioPlayback(media, output)
    window = TakeReviewWindow(
        TakeReviewPresenter(gateway, playback, keeper_gateway=gateway)
    )
    gateway.setParent(window)
    playback.setParent(window)
    media.setParent(playback)
    output.setParent(media)
    return window


def create_workspace_window(
    database: Path,
    listener: Optional[BlindListener] = None,
    mureka_service: Optional[MurekaService] = None,
    fal_service: Optional[FalService] = None,
    wavespeed_service: Optional[WaveSpeedService] = None,
) -> PassagesWindow:
    connection = partial(connect, database)
    with connection() as opened:
        initialize_schema(opened)
    store = SqlitePassageStore(connection)
    storage = SqliteRecordingStorage(connection)
    deletion = SqliteProductionDeletion(connection)
    disk = LocalWorkspaceDiskSpace(database)
    scripture = ScriptureReferenceIndex()
    parser = GreedyScriptureParser()
    planning = QtPassageGateway(
        PreviewPassage(scripture, parser),
        ProposeSongBoundaries(scripture, parser, OfflineBoundaryArtist()),
        SavePassage(scripture, parser, store),
    )
    planner = PassagePlanner(PassagePresenter(planning))
    planning.setParent(planner)
    arrangements = SqliteArrangementStore(connection)
    preview = ArrangementPreview()
    ledger = SqliteProductionRuns(connection)
    generator = SpokenPerformance(speak)
    preparation = MurekaPreparation(OfflineVocalArtist())
    mureka = preparation.identity()
    labels = {generator.identity(): "macOS speech", mureka: "Mureka · O2"}
    preparations: tuple[RequestPreparation, ...] = (preparation,)
    credentials = SystemCredentials(system_keyring)
    recovery: dict[GeneratorIdentity, Callable[[], GenerationRecovery]] = {
        generator.identity(): lambda: generator
    }
    quoted: tuple[QuotedSubmission, ...] = ()
    if mureka_service is not None:
        supply = partial(SupplyKey, credentials, mureka.provider)
        quoted = (MurekaSubmission(mureka_service, supply, ledger),)
        recovery[mureka] = partial(MurekaRecovery, mureka_service, supply)
    if fal_service is not None:
        fal = FalPreparation(OfflineVocalArtist())
        labels[fal.identity()] = "fal · Mureka O2"
        preparations += (fal,)
        quoted += (FalSubmission(fal_service, ledger),)
        recovery[fal.identity()] = partial(FalRecovery, fal_service)
    if wavespeed_service is not None:
        wavespeed = WaveSpeedPreparation()
        labels[wavespeed.identity()] = "WaveSpeed · Mureka O2"
        preparations += (wavespeed,)
        quoted += (WaveSpeedSubmission(wavespeed_service, ledger),)
        recovery[wavespeed.identity()] = partial(WaveSpeedRecovery, wavespeed_service)
    preferences = GeneratorPreferences(
        SqlitePreferences(connection), labels, generator.identity()
    )
    selection = GeneratorSelection(
        preferences,
        (generator,),
        preparations,
        quoted,
        max_ledger_amount=ledger.max_ledger_amount,
    )
    generated_takes = SqliteTakeStore(connection, WavPackCodec())
    gateway = QtArrangementGateway(
        PreviewArrangement(arrangements, OfflineArtist(), preview),
        ApproveArrangement(arrangements, preview),
        LatestArrangement(arrangements),
        InspectGeneration(ledger, selection, arrangements, recovery.keys()),
        GenerateTakes(arrangements, ledger, selection, generated_takes),
        ResumeGeneration(ledger, recovery, generated_takes),
    )
    window = PassagesWindow(
        ListPassages(store),
        planner,
        arranging=ArrangementPresenter(gateway),
        settings=SettingsActions(
            InspectPreferences(preferences),
            SelectGenerator(preferences),
            InspectKey(credentials, mureka.provider),
            SaveKey(credentials, mureka.provider),
            RemoveKey(credentials, mureka.provider),
        ),
        open_existing_takes=partial(_wire_existing_takes, database, listener),
        open_song_passage=partial(_wire_song_passage, database, listener),
        recording_storage=GetRecordingStorage(storage, disk),
        set_recording_limit=SetRecordingLimit(storage, disk),
        deletion=PassagePlanDeletionActions(
            PreviewPassagePlanDeletion(deletion), DeletePassagePlan(deletion)
        ),
    )
    gateway.setParent(window)
    return window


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
