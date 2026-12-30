"""Launch the desktop workbench with a local SQLite workspace."""

import argparse
from collections.abc import Callable, Iterator, Sequence
from dataclasses import dataclass
from decimal import Decimal
from functools import partial
from http.client import HTTPSConnection
from pathlib import Path
from sqlite3 import Error
from time import time
from typing import Optional

from PySide6.QtCore import QTimer
from PySide6.QtMultimedia import QAudioOutput, QMediaPlayer
from PySide6.QtWidgets import QApplication

from bible_music.app.arranging.arranging import (
    ApproveArrangement,
    ArrangementPreview,
    LatestArrangement,
    PreviewArrangement,
)
from bible_music.app.generation.delegation import (
    CommissionNextRequest,
    DelegateBatch,
    InspectBatch,
    InterveneInBatch,
)
from bible_music.app.generation.generation import (
    FreeGenerator,
    GenerateTakes,
    GeneratorOption,
    GeneratorSelection,
    InspectGeneration,
    PreviewedGenerator,
    ResumeGeneration,
)
from bible_music.app.generation.ports.outbound import (
    GenerationRecovery,
    TakeRegistration,
)
from bible_music.app.generation.recovery import (
    GetRecoverySchedule,
    RecoverDueGeneration,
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
from bible_music.app.production_objectives.objectives import (
    InspectProductionObjective,
    SaveProductionObjective,
)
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
from bible_music.app.take_review.listen_to_take import (
    ListenToTake,
    ListPendingReviews,
    ResumeAutomaticReview,
)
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
from bible_music.desktop_adapter.settings import ProviderKeyActions, SettingsActions
from bible_music.desktop_adapter.take_review import TakeReviewWindow
from bible_music.desktop_adapter.take_review_gateway import (
    Keepers,
    QtTakeReviewGateway,
    TakeDeletionActions,
)
from bible_music.desktop_adapter.take_review_presenter import TakeReviewPresenter
from bible_music.desktop_adapter.workspace_recovery import WorkspaceRecovery
from bible_music.desktop_adapter.workspace_reviews import WorkspaceReviews
from bible_music.domain.generation_request import GeneratedPerformance
from bible_music.domain.offline_artist import OfflineArtist
from bible_music.domain.scripture import SongPassage
from bible_music.domain.scripture_parsing import GreedyScriptureParser
from bible_music.domain.take import Take
from bible_music.generation_adapter.fal import FalPreparation
from bible_music.generation_adapter.fal_generation import FalRecovery, FalSubmission
from bible_music.generation_adapter.fal_http import FalService
from bible_music.generation_adapter.mureka import O2, MurekaPreparation
from bible_music.generation_adapter.mureka_generation import (
    MurekaRecovery,
    MurekaSubmission,
)
from bible_music.generation_adapter.mureka_http import MurekaService
from bible_music.generation_adapter.speech import SpokenPerformance, speak
from bible_music.generation_adapter.wavespeed import WAVESPEED_O2, WaveSpeedPreparation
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
from bible_music.storage_adapter.production_objectives import SqliteProductionObjectives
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


@dataclass(frozen=True)
class InstalledGenerator:
    """One desktop choice. Recovery construction and identity checks are local."""

    label: str
    option: GeneratorOption
    recover: Callable[[], GenerationRecovery] | None = None

    def __post_init__(self) -> None:
        identity = self.option.identity
        if self.recover is None:
            if (
                isinstance(self.option, FreeGenerator)
                or self.option.submitter is not None
            ):
                raise ValueError(f"Missing recovery client for {identity}.")
        elif self.recover().identity() != identity:
            raise ValueError(f"Wrong recovery client for {identity}.")


def _song_generators(
    ledger: SqliteProductionRuns,
    credentials: SystemCredentials,
    mureka: Optional[MurekaService],
    fal: Optional[FalService],
    wavespeed: Optional[WaveSpeedService],
) -> Iterator[InstalledGenerator]:
    preparation = MurekaPreparation(OfflineVocalArtist())
    if mureka is None:
        yield InstalledGenerator("Mureka · O2", PreviewedGenerator(preparation))
    else:
        supply = partial(SupplyKey, credentials, O2.provider)
        yield InstalledGenerator(
            "Mureka · O2",
            PreviewedGenerator(preparation, MurekaSubmission(mureka, supply, ledger)),
            partial(MurekaRecovery, mureka, supply),
        )
    if fal is not None:
        yield InstalledGenerator(
            "fal · Mureka O2",
            PreviewedGenerator(
                FalPreparation(OfflineVocalArtist()), FalSubmission(fal, ledger)
            ),
            partial(FalRecovery, fal),
        )
    if wavespeed is not None:
        yield InstalledGenerator(
            "WaveSpeed · Mureka O2",
            PreviewedGenerator(
                WaveSpeedPreparation(), WaveSpeedSubmission(wavespeed, ledger, ledger)
            ),
            partial(WaveSpeedRecovery, wavespeed, ledger),
        )


def _provider_keys(
    credentials: SystemCredentials, provider: str, label: str, notice: str
) -> ProviderKeyActions:
    return ProviderKeyActions(
        label,
        notice,
        InspectKey(credentials, provider),
        SaveKey(credentials, provider),
        RemoveKey(credentials, provider),
    )


def _settings(
    preferences: GeneratorPreferences,
    credentials: SystemCredentials,
    mureka: Optional[MurekaService],
    wavespeed: Optional[WaveSpeedService],
) -> SettingsActions:
    keys = [
        _provider_keys(
            credentials,
            O2.provider,
            "Mureka",
            "Direct Mureka · Preview only. No key required."
            if mureka is None
            else "For direct Mureka requests.",
        )
    ]
    if wavespeed is not None:
        keys.append(
            _provider_keys(
                credentials,
                WAVESPEED_O2.provider,
                "WaveSpeed",
                "WaveSpeed · Mureka O2 uses paid generation. Authorizing sends the lyrics "
                "and prompt. Anyone with the recording link can download it. "
                "Opening a workspace can automatically check jobs and download recordings.",
            )
        )
    return SettingsActions(
        InspectPreferences(preferences), SelectGenerator(preferences), tuple(keys)
    )


def _wavespeed(credentials: SystemCredentials) -> WaveSpeedService:
    # One observed O2 purchase included status checks and repeat WAV retrieval.
    return WaveSpeedService(
        HTTPSConnection,
        partial(SupplyKey, credentials, WAVESPEED_O2.provider),
        reads_usd=Decimal(0),
        now=time,
    )


@dataclass(frozen=True)
class _NotifyRegistration:
    """Wake the workspace after each commit, even during a multi-result transfer."""

    store: TakeRegistration
    notify: Callable[[], None]

    def register_generated_take(
        self,
        run_id: str,
        operation_id: str,
        take: Take,
        performance: GeneratedPerformance,
    ) -> str:
        registered = self.store.register_generated_take(
            run_id, operation_id, take, performance
        )
        self.notify()
        return registered


def create_workspace_window(
    database: Path,
    listener: Optional[BlindListener] = None,
    mureka_service: Optional[MurekaService] = None,
    fal_service: Optional[FalService] = None,
    install_wavespeed: Optional[
        Callable[[SystemCredentials], WaveSpeedService]
    ] = _wavespeed,
    recovery_timer: Callable[[], QTimer] = QTimer,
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
    credentials = SystemCredentials(system_keyring)
    wavespeed_service = (
        install_wavespeed(credentials) if install_wavespeed is not None else None
    )
    speech = SpokenPerformance(speak)
    default = InstalledGenerator("macOS speech", FreeGenerator(speech), lambda: speech)
    installed = (
        default,
        *_song_generators(
            ledger, credentials, mureka_service, fal_service, wavespeed_service
        ),
    )
    preferences = GeneratorPreferences(
        SqlitePreferences(connection),
        {item.option.identity: item.label for item in installed},
        default.option.identity,
    )
    selection = GeneratorSelection(
        preferences,
        tuple(item.option for item in installed),
        max_ledger_amount=ledger.max_ledger_amount,
    )
    recovery = {
        item.option.identity: item.recover
        for item in installed
        if item.recover is not None
    }
    generated_takes = SqliteTakeStore(connection, WavPackCodec())
    reviews = SqliteTakeReviewStore(connection)
    listening = WorkspaceReviews(
        ListPendingReviews(reviews),
        ResumeAutomaticReview(generated_takes, generated_takes, listener, reviews)
        if listener is not None
        else None,
    )
    registration = _NotifyRegistration(generated_takes, listening.registered.emit)
    resume = ResumeGeneration(ledger, recovery, registration)
    observation = None
    if wavespeed_service is not None and wavespeed_service.reads_usd == 0:
        now = wavespeed_service.now
        schedule = GetRecoverySchedule(ledger, {WAVESPEED_O2}, now)
        observation = WorkspaceRecovery(
            schedule,
            RecoverDueGeneration(ledger, schedule, resume),
            now,
            recovery_timer(),
        )
    objectives = SqliteProductionObjectives(connection)
    gateway = QtArrangementGateway(
        PreviewArrangement(arrangements, OfflineArtist(), preview),
        ApproveArrangement(arrangements, preview),
        LatestArrangement(arrangements),
        InspectGeneration(ledger, selection, arrangements, recovery.keys()),
        GenerateTakes(arrangements, ledger, selection, registration),
        resume,
        observation,
        inspect_objective=InspectProductionObjective(objectives, preferences),
        save_objective=SaveProductionObjective(objectives),
        inspect_batch=InspectBatch(arrangements, ledger, selection),
        intervene=InterveneInBatch(ledger),
        delegate_batch=DelegateBatch(arrangements, ledger, selection, registration),
        commission_next=CommissionNextRequest(
            arrangements, ledger, selection, registration
        ),
    )
    window = PassagesWindow(
        ListPassages(store),
        planner,
        arranging=ArrangementPresenter(gateway),
        recovery=observation,
        reviews=listening,
        settings=_settings(preferences, credentials, mureka_service, wavespeed_service),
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
