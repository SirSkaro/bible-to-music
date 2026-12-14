"""Run take review use cases on a Qt worker and deliver presentation facts."""

from __future__ import annotations

import logging
from collections.abc import Callable
from dataclasses import dataclass
from functools import partial
from typing import NamedTuple, Optional

from PySide6.QtCore import QObject, Qt, QThread, Slot

from bible_music.app.take_review.commands import (
    ChooseKeeperCommand,
    CleanUpSongPassageCommand,
    DeleteTakeCommand,
    ExportKeeperCommand,
    ExportWavCommand,
    ListenToTakeCommand,
    RecordRubricReviewCommand,
    RegisterRepairCommand,
)
from bible_music.app.take_review.errors import (
    TakeAudioUnavailable,
    TakeReviewStorageError,
)
from bible_music.app.take_review.ports.inbound import (
    ChooseKeeperPort,
    CleanUpSongPassagePort,
    DeleteTakePort,
    ExportKeeperPort,
    ExportWavPort,
    GetAudioRevisionPort,
    GetAuditionAudioPort,
    GetFinalistsPort,
    GetKeeperSelectionPort,
    GetSavedTakeReviewPort,
    GetTakePort,
    ListenToTakePort,
    ListSavedTakeReviewsPort,
    PreviewSongPassageCleanupPort,
    PreviewTakeDeletionPort,
    RecordRubricReviewPort,
    RegisterRepairPort,
)
from bible_music.app.take_review.queries import (
    GetAudioRevisionQuery,
    GetAuditionAudioQuery,
    GetFinalistsQuery,
    GetKeeperSelectionQuery,
    GetSavedTakeReviewQuery,
    GetTakeQuery,
    ListSavedTakeReviewsQuery,
    PreviewSongPassageCleanupQuery,
    PreviewTakeDeletionQuery,
)
from bible_music.app.take_review.views import (
    AuditionWindowView,
    BrowseTakesView,
    FinalistListView,
    FinalistView,
    KeeperSelectionView,
    ProducerRubricView,
    SavedKeeperView,
    SavedTakeReviewSummaryView,
    SongPassageCleanupView,
    SongPassageView,
    TakeReviewView,
    TakeView,
)
from bible_music.app.views import DeletionImpactView
from bible_music.domain.production_deletion import SongPassageRetention
from bible_music.domain.scripture import (
    PassagePlanRevision,
    ScriptureRange,
    SongPassage,
)
from bible_music.domain.take import AudioRevisionRef

from .production_deletion import cleanup_description, deletion_description
from .take_review_gateway_contract import (
    ArrangementPlacement,
    AudioLoad,
    AudioRevision,
    AudioRevisionReference,
    AuditionAudio,
    AuditionWindow,
    Finalist,
    FinalistComparison,
    Finalists,
    Finding,
    KeeperSelection,
    OpenedReview,
    OpenedTake,
    PlacementOrigin,
    RegisteredTake,
    RetainedTakes,
    ReviewSummary,
    Rubric,
    RubricJudgment,
    SavedKeeper,
    SavedReview,
    SavedReviewResult,
    SongPassageCleanupResult,
    SongPassageReference,
    SongPassageTakes,
)

_LOG = logging.getLogger(__name__)

_RETENTION_POLICIES = {
    RetainedTakes.KEEPER: SongPassageRetention.KEEPER_TAKE,
    RetainedTakes.SAVED_FINALISTS: SongPassageRetention.SAVED_FINALIST_TAKES,
}


class TakeDeletionActions(NamedTuple):
    preview: PreviewTakeDeletionPort
    delete: DeleteTakePort


@dataclass(frozen=True)
class Keepers:
    record_rubric_review: RecordRubricReviewPort
    choose_keeper: ChooseKeeperPort
    export_keeper: ExportKeeperPort
    get_keeper_selection: GetKeeperSelectionPort
    get_finalists: GetFinalistsPort
    preview_cleanup: PreviewSongPassageCleanupPort
    clean_up: CleanUpSongPassagePort


class _BackgroundTask(QThread):
    def __init__(self, work: Callable[[], Callable[[], None]], parent: QObject) -> None:
        super().__init__(parent)
        self._work = work
        self._deliver: Callable[[], None]

    def run(self) -> None:
        self._deliver = self._work()

    def take_delivery(self) -> Callable[[], None]:
        deliver = self._deliver
        del self._deliver
        del self._work
        return deliver


class QtTakeReviewGateway(QObject):
    def __init__(
        self,
        get_take: GetTakePort,
        get_saved: GetSavedTakeReviewPort,
        get_audition_audio: GetAuditionAudioPort,
        export_wav: ExportWavPort,
        browse_takes: Callable[[], BrowseTakesView],
        list_saved_reviews: ListSavedTakeReviewsPort,
        listen_to_take: Optional[ListenToTakePort] = None,
        *,
        get_audio_revision: GetAudioRevisionPort,
        register_repair: RegisterRepairPort,
        deletion: TakeDeletionActions,
        keepers: Optional[Keepers] = None,
    ) -> None:
        super().__init__()
        self._get_take = get_take
        self._get_audio_revision = get_audio_revision
        self._get_saved = get_saved
        self._get_audition_audio = get_audition_audio
        self._export_wav = export_wav
        self._listen_to_take = listen_to_take
        self._browse_takes = browse_takes
        self._list_saved_reviews = list_saved_reviews
        self._register_repair = register_repair
        self._deletion = deletion
        self._keepers = keepers
        self._task: Optional[_BackgroundTask] = None

    def listener_available(self) -> bool:
        return self._listen_to_take is not None

    def keepers_available(self) -> bool:
        return self._keepers is not None

    def browse_takes(
        self,
        on_success: Callable[[tuple[SongPassageTakes, ...]], None],
        on_error: Callable[[str], None],
    ) -> None:
        self._perform(
            lambda: _song_passage_takes(self._browse_takes()),
            on_success,
            on_error,
        )

    def delete_take(
        self,
        take_id: str,
        confirm: Callable[[str, str], bool],
        on_success: Callable[[bool], None],
        on_error: Callable[[str], None],
    ) -> None:
        def previewed(deletion: DeletionImpactView) -> None:
            if confirm(*deletion_description(deletion)):
                self._perform(
                    partial(self._deletion.delete, DeleteTakeCommand(take_id)),
                    lambda _: on_success(True),
                    on_error,
                )
            else:
                on_success(False)

        self._perform(
            partial(self._deletion.preview, PreviewTakeDeletionQuery(take_id)),
            previewed,
            on_error,
        )

    def clean_up_song_passage(
        self,
        passage: SongPassageReference,
        retention: RetainedTakes,
        confirm: Callable[[str, str], bool],
        on_success: Callable[[SongPassageCleanupResult], None],
        on_error: Callable[[str], None],
    ) -> None:
        song_passage = _song_passage(passage)
        policy = _RETENTION_POLICIES[retention]

        def previewed(preview: SongPassageCleanupView) -> None:
            if not preview.deletion.take_ids:
                on_success(
                    SongPassageCleanupResult((), "There are no other takes to remove.")
                )
            elif confirm(*cleanup_description(preview)):
                command = CleanUpSongPassageCommand(
                    song_passage, policy, preview.saved_shortlist_id
                )
                self._perform(
                    lambda: self._keeper_ports.clean_up(command),
                    lambda impact: on_success(
                        SongPassageCleanupResult(
                            impact.take_ids, "Song passage cleaned up."
                        )
                    ),
                    on_error,
                )
            else:
                on_success(SongPassageCleanupResult((), "Cleanup canceled."))

        query = PreviewSongPassageCleanupQuery(song_passage, policy)
        self._perform(
            lambda: self._keeper_ports.preview_cleanup(query), previewed, on_error
        )

    def open_take(
        self,
        take_id: str,
        cached_audio: Optional[AuditionAudio],
        on_success: Callable[[OpenedTake], None],
        on_error: Callable[[str], None],
    ) -> None:
        self._perform(
            lambda: self._opened_take(
                self._get_take(GetTakeQuery(take_id)), cached_audio
            ),
            on_success,
            on_error,
        )

    def open_audio_revision(
        self,
        take_id: str,
        audio_revision: str,
        cached_audio: Optional[AuditionAudio],
        on_success: Callable[[OpenedTake], None],
        on_error: Callable[[str], None],
    ) -> None:
        query = GetAudioRevisionQuery(AudioRevisionRef(take_id, audio_revision))
        self._perform(
            lambda: self._opened_take(self._get_audio_revision(query), cached_audio),
            on_success,
            on_error,
        )

    def _opened_take(
        self, take: TakeView, cached_audio: Optional[AuditionAudio]
    ) -> OpenedTake:
        revision = AudioRevisionRef(take.take_id, take.audio_revision)
        return OpenedTake(
            _registered_take(take),
            self._review_history(revision),
            self._load_audio(revision, cached_audio),
        )

    def register_repair(
        self,
        take_id: str,
        parent_revision: str,
        source: str,
        join_cues_ms: tuple[int, ...],
        on_success: Callable[[OpenedTake], None],
        on_error: Callable[[str], None],
    ) -> None:
        def register() -> OpenedTake:
            parent = AudioRevisionRef(take_id, parent_revision)
            take = self._register_repair(
                RegisterRepairCommand(parent, source, join_cues_ms)
            )
            revision = AudioRevisionRef(take.take_id, take.audio_revision)
            return OpenedTake(
                _registered_take(take), (), self._load_audio(revision, None)
            )

        self._perform(register, on_success, on_error)

    def open_saved_review(
        self,
        review_id: str,
        cached_audio: Optional[AuditionAudio],
        on_success: Callable[[OpenedReview], None],
        on_error: Callable[[str], None],
    ) -> None:
        self._perform(
            lambda: self._opened_review(
                self._get_saved(GetSavedTakeReviewQuery(review_id)), cached_audio
            ),
            on_success,
            on_error,
        )

    def review_take(
        self,
        take_id: str,
        audio_revision: str,
        cached_audio: Optional[AuditionAudio],
        on_success: Callable[[SavedReviewResult], None],
        on_error: Callable[[str], None],
    ) -> None:
        listen = self._listen_to_take
        if listen is None:
            on_error("A listener is unavailable.")
            return

        def save_and_refresh() -> SavedReviewResult:
            revision = AudioRevisionRef(take_id, audio_revision)
            review = listen(ListenToTakeCommand(revision))
            opened = self._opened_review(review, cached_audio)
            try:
                history = self._review_history(revision)
            except Exception:
                _LOG.exception("The saved review history could not be refreshed.")
                history = None
            return SavedReviewResult(opened, history)

        self._perform(save_and_refresh, on_success, on_error)

    def export_wav(
        self,
        take_id: str,
        audio_revision: str,
        destination: str,
        on_success: Callable[[str], None],
        on_error: Callable[[str], None],
    ) -> None:
        self._perform(
            lambda: (
                self._export_wav(
                    ExportWavCommand(
                        AudioRevisionRef(take_id, audio_revision), destination
                    )
                ).destination
            ),
            on_success,
            on_error,
        )

    def record_rubric_review(
        self,
        recording: AudioRevisionReference,
        judgment: RubricJudgment,
        blind_review_id: Optional[str],
        on_success: Callable[[Rubric], None],
        on_error: Callable[[str], None],
    ) -> None:
        name, revision, criteria = judgment.rubric
        command = RecordRubricReviewCommand(
            AudioRevisionRef(recording.take_id, recording.revision),
            name,
            revision,
            criteria,
            judgment.eligible,
            judgment.score,
            judgment.reason,
            judgment.full_mix_heard,
            judgment.joins_heard,
            blind_review_id,
        )
        self._perform(
            lambda: _rubric(self._keeper_ports.record_rubric_review(command).rubric),
            on_success,
            on_error,
        )

    def get_keeper_selection(
        self,
        passage: SongPassageReference,
        on_success: Callable[[KeeperSelection], None],
        on_error: Callable[[str], None],
    ) -> None:
        self._perform(
            lambda: self._load_keeper_selection(_song_passage(passage)),
            on_success,
            on_error,
        )

    def compare_finalists(
        self,
        passage: SongPassageReference,
        rubric_name: str,
        rubric_revision: str,
        count: int,
        on_success: Callable[[FinalistComparison], None],
        on_error: Callable[[str], None],
    ) -> None:
        def compare() -> FinalistComparison:
            song_passage = _song_passage(passage)
            query = GetFinalistsQuery(song_passage, rubric_name, rubric_revision, count)
            return FinalistComparison(
                _finalists(self._keeper_ports.get_finalists(query)),
                self._load_keeper_selection(song_passage),
            )

        self._perform(compare, on_success, on_error)

    def audition_audio_revision(
        self,
        recording: AudioRevisionReference,
        cached_audio: Optional[AuditionAudio],
        on_success: Callable[[AudioLoad], None],
        on_error: Callable[[str], None],
    ) -> None:
        revision = AudioRevisionRef(recording.take_id, recording.revision)
        self._perform(
            lambda: self._load_audio(revision, cached_audio), on_success, on_error
        )

    def choose_keeper(
        self,
        passage: SongPassageReference,
        recording: AudioRevisionReference,
        review_ids: tuple[str, ...],
        on_success: Callable[[SavedKeeper], None],
        on_error: Callable[[str], None],
    ) -> None:
        command = ChooseKeeperCommand(
            _song_passage(passage),
            AudioRevisionRef(recording.take_id, recording.revision),
            review_ids,
        )
        self._perform(
            lambda: _saved_keeper(self._keeper_ports.choose_keeper(command)),
            on_success,
            on_error,
        )

    def export_keeper(
        self,
        passage: SongPassageReference,
        keeper: AudioRevisionReference,
        destination: str,
        on_success: Callable[[str], None],
        on_error: Callable[[str], None],
    ) -> None:
        command = ExportKeeperCommand(
            _song_passage(passage),
            AudioRevisionRef(keeper.take_id, keeper.revision),
            destination,
        )
        self._perform(
            lambda: self._keeper_ports.export_keeper(command).destination,
            on_success,
            on_error,
        )

    @property
    def _keeper_ports(self) -> Keepers:
        if self._keepers is None:
            raise LookupError("Keeper selection is unavailable.")
        return self._keepers

    def _load_keeper_selection(self, passage: SongPassage) -> KeeperSelection:
        view = self._keeper_ports.get_keeper_selection(GetKeeperSelectionQuery(passage))
        return _keeper_selection(view)

    def _perform[Result](
        self,
        operation: Callable[[], Result],
        on_success: Callable[[Result], None],
        on_error: Callable[[str], None],
    ) -> None:
        def work() -> Callable[[], None]:
            try:
                return partial(on_success, operation())
            except (LookupError, ValueError, TakeReviewStorageError) as error:
                return partial(on_error, str(error))
            except Exception:
                _LOG.exception("The desktop review operation failed.")
                return partial(
                    on_error, "The review operation failed. See the log for details."
                )

        self._task = _BackgroundTask(work, self)
        self._task.finished.connect(
            self._finish_task, Qt.ConnectionType.QueuedConnection
        )
        self._task.start()

    @Slot()
    def _finish_task(self) -> None:
        task = self._task
        self._task = None
        if task is not None:
            # The queued signal can arrive before Qt has released the native thread.
            task.wait()
            deliver = task.take_delivery()
            task.deleteLater()
            deliver()

    def _load_audio(
        self, revision: AudioRevisionRef, cached: Optional[AuditionAudio]
    ) -> AudioLoad:
        if cached is not None and (cached.take_id, cached.audio_revision) == (
            revision.take_id,
            revision.revision,
        ):
            return AudioLoad(cached)
        try:
            audio = self._get_audition_audio(GetAuditionAudioQuery(revision))
            return AudioLoad(
                AuditionAudio(audio.take_id, audio.audio_revision, audio.wav)
            )
        except (TakeAudioUnavailable, TakeReviewStorageError) as error:
            return AudioLoad(None, str(error))
        except Exception:
            _LOG.exception("The audition audio could not be loaded.")
            return AudioLoad(None, "The audition audio could not be loaded.")

    def _opened_review(
        self, review: TakeReviewView, cached_audio: Optional[AuditionAudio]
    ) -> OpenedReview:
        revision = AudioRevisionRef(review.take_id, review.audio_revision)
        return OpenedReview(
            _saved_review(review), self._load_audio(revision, cached_audio)
        )

    def _review_history(self, revision: AudioRevisionRef) -> tuple[ReviewSummary, ...]:
        history = self._list_saved_reviews(ListSavedTakeReviewsQuery(revision))
        return tuple(_review_summary(review) for review in history.reviews)


def _song_passage_takes(browse: BrowseTakesView) -> tuple[SongPassageTakes, ...]:
    return tuple(
        SongPassageTakes(_song_passage_reference(group.song_passage), group.take_ids)
        for group in browse.passages
    )


def _rubric(view: ProducerRubricView) -> Rubric:
    return Rubric(view.name, view.revision, view.criteria)


def _finalist(view: FinalistView) -> Finalist:
    return Finalist(
        view.review_id, view.take_id, view.audio_revision, view.score, view.reason
    )


def _finalists(view: FinalistListView) -> Finalists:
    return Finalists(
        _rubric(view.rubric),
        tuple(_finalist(item) for item in view.finalists),
    )


def _saved_keeper(view: SavedKeeperView) -> SavedKeeper:
    return SavedKeeper(_finalists(view.shortlist), _finalist(view.keeper))


def _keeper_selection(view: KeeperSelectionView) -> KeeperSelection:
    return KeeperSelection(
        tuple(_rubric(item) for item in view.rubrics),
        None if view.saved is None else _saved_keeper(view.saved),
    )


def _song_passage(reference: SongPassageReference) -> SongPassage:
    return SongPassage(
        PassagePlanRevision(reference.plan_id, reference.plan_revision),
        ScriptureRange(
            reference.edition, reference.source_start, reference.source_stop
        ),
    )


def _song_passage_reference(passage: SongPassageView) -> SongPassageReference:
    return SongPassageReference(
        passage.plan_id,
        passage.plan_revision,
        passage.edition,
        passage.source_start,
        passage.source_stop,
    )


def _registered_take(take: TakeView) -> RegisteredTake:
    return RegisteredTake(
        take.take_id,
        take.audio_revision,
        take.arrangement_id,
        take.arrangement_revision,
        tuple(
            ArrangementPlacement(
                line.section,
                line.voice,
                line.words,
                PlacementOrigin(line.origin),
                echo_of=line.echo_of,
                overlaps_with=line.overlaps_with,
            )
            for line in take.arrangement.placements
        ),
        _song_passage_reference(take.song_passage),
        tuple(
            AudioRevision(
                item.revision, item.parent_revision, item.join_cues_ms, item.duration_ms
            )
            for item in take.audio_revisions
        ),
    )


def _review_summary(review: SavedTakeReviewSummaryView) -> ReviewSummary:
    return ReviewSummary(
        review.review_id,
        review.listener,
        str(review.evidence_source),
        str(review.outcome),
        review.created_at,
    )


def _audition_window(window: Optional[AuditionWindowView]) -> Optional[AuditionWindow]:
    if window is None:
        return None
    return AuditionWindow(window.start_ms, window.end_ms, str(window.precision))


def _saved_review(review: TakeReviewView) -> SavedReview:
    return SavedReview(
        review.review_id,
        review.take_id,
        review.audio_revision,
        review.arrangement_id,
        review.arrangement_revision,
        review.listener,
        str(review.evidence_source),
        str(review.outcome),
        tuple(
            Finding(
                tuple(word.text for word in finding.expected_words),
                tuple(
                    dict.fromkeys(
                        word.placement_index for word in finding.expected_words
                    )
                ),
                _audition_window(finding.audition_window),
                tuple(word.text for word in finding.observed_words),
                unresolved=finding.unresolved,
                voices=finding.voices,
            )
            for finding in review.findings
        ),
        tuple(word.text for word in review.observed_words),
    )
