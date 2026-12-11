"""Run take review use cases on a Qt worker and deliver presentation facts."""

from __future__ import annotations

import logging
from collections.abc import Callable
from functools import partial
from typing import Optional

from PySide6.QtCore import QObject, Qt, QThread, Slot

from bible_music.app.take_review.commands import (
    ExportWavCommand,
    ListenToTakeCommand,
    RegisterRepairCommand,
)
from bible_music.app.take_review.errors import (
    TakeAudioUnavailable,
    TakeReviewStorageError,
)
from bible_music.app.take_review.ports.inbound import (
    BrowseTakesPort,
    ExportWavPort,
    GetAuditionAudioPort,
    GetSavedTakeReviewPort,
    GetTakePort,
    ListenToTakePort,
    ListSavedTakeReviewsPort,
    RegisterRepairPort,
)
from bible_music.app.take_review.queries import (
    BrowseTakesQuery,
    GetAuditionAudioQuery,
    GetSavedTakeReviewQuery,
    GetTakeQuery,
    ListSavedTakeReviewsQuery,
)
from bible_music.app.take_review.views import (
    AuditionWindowView,
    BrowseTakesView,
    SavedTakeReviewSummaryView,
    TakeReviewView,
    TakeView,
)
from bible_music.domain.take import AudioRevisionRef

from .take_review_gateway_contract import (
    ArrangementPlacement,
    AudioLoad,
    AudioRevision,
    AuditionAudio,
    AuditionWindow,
    Finding,
    OpenedReview,
    OpenedTake,
    RegisteredTake,
    ReviewSummary,
    SavedReview,
    SavedReviewResult,
    SongPassageTakes,
)

_LOG = logging.getLogger(__name__)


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
        browse_takes: BrowseTakesPort,
        list_saved_reviews: ListSavedTakeReviewsPort,
        listen_to_take: Optional[ListenToTakePort] = None,
        *,
        register_repair: RegisterRepairPort,
    ) -> None:
        super().__init__()
        self._get_take = get_take
        self._get_saved = get_saved
        self._get_audition_audio = get_audition_audio
        self._export_wav = export_wav
        self._listen_to_take = listen_to_take
        self._browse_takes = browse_takes
        self._list_saved_reviews = list_saved_reviews
        self._register_repair = register_repair
        self._task: Optional[_BackgroundTask] = None

    def listener_available(self) -> bool:
        return self._listen_to_take is not None

    def browse_takes(
        self,
        on_success: Callable[[tuple[SongPassageTakes, ...]], None],
        on_error: Callable[[str], None],
    ) -> None:
        self._perform(
            lambda: _song_passage_takes(self._browse_takes(BrowseTakesQuery())),
            on_success,
            on_error,
        )

    def open_take(
        self,
        take_id: str,
        cached_audio: Optional[AuditionAudio],
        on_success: Callable[[OpenedTake], None],
        on_error: Callable[[str], None],
        audio_revision: Optional[str] = None,
    ) -> None:
        def load() -> OpenedTake:
            take = self._get_take(GetTakeQuery(take_id, audio_revision))
            revision = AudioRevisionRef(take.take_id, take.audio_revision)
            return OpenedTake(
                _registered_take(take),
                self._review_history(revision),
                self._load_audio(revision, cached_audio),
            )

        self._perform(load, on_success, on_error)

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
        SongPassageTakes(
            passage.plan_id,
            passage.plan_revision,
            passage.edition,
            passage.source_start,
            passage.source_stop,
            passage.take_ids,
        )
        for passage in browse.passages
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
                line.repeat,
                echo_of=line.echo_of,
                overlaps_with=line.overlaps_with,
            )
            for line in take.arrangement.placements
        ),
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
