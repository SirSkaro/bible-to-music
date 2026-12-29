"""Run requested local blind reviews serially, independent of provider polling."""

from collections import deque
from functools import partial

from PySide6.QtCore import Qt, Signal, Slot

from bible_music.app.take_review.commands import ResumeAutomaticReviewCommand
from bible_music.app.take_review.errors import (
    TakeAudioUnavailable,
    TakeReviewInputNotFound,
    TakeReviewStorageError,
)
from bible_music.app.take_review.ports.inbound import (
    ListPendingReviewsPort,
    ResumeAutomaticReviewPort,
)
from bible_music.app.take_review.queries import ListPendingReviewsQuery
from bible_music.app.take_review.views import AutomaticReviewView, PendingReviewsView
from bible_music.domain.take import AudioRevisionRef

from .background import BackgroundGateway
from .take_review_gateway import present_review_summary
from .take_review_gateway_contract import AudioRevisionReference


class WorkspaceReviews(BackgroundGateway):
    """Coalesce notifications. Reopen to retry a failed listen or resume the queue."""

    registered = Signal()
    status = Signal(str)
    drained = Signal()
    saved = Signal(object, object)

    def __init__(
        self, pending: ListPendingReviewsPort, resume: ResumeAutomaticReviewPort | None
    ) -> None:
        super().__init__(
            (
                TakeReviewStorageError,
                TakeAudioUnavailable,
                TakeReviewInputNotFound,
                ValueError,
            ),
            "Local blind review failed.",
        )
        self.registered.connect(self.wake, Qt.ConnectionType.QueuedConnection)
        self._pending = pending
        self._resume = resume
        self._queue: deque[AudioRevisionRef] = deque()
        self._paused: set[AudioRevisionRef] = set()
        self._busy = False
        self._again = False
        self._closing = False

    @Slot()
    def wake(self) -> None:
        if self._closing:
            return
        if self._busy:
            self._again = True
            return
        self._busy = True
        self._perform(
            partial(self._pending, ListPendingReviewsQuery()),
            self._listed,
            self._failed,
        )

    def _listed(self, pending: PendingReviewsView) -> None:
        for item in pending.originals:
            ref = AudioRevisionRef(item.take_id, item.revision)
            if ref not in self._paused:
                self._queue.append(ref)
        self._advance()

    def _advance(self) -> None:
        if self._closing:
            self._busy = False
            self.drained.emit()
        elif self._queue and self._resume is not None:
            ref = self._queue.popleft()
            self.status.emit(f"Listening locally to take {ref.take_id}…")
            self._perform(
                partial(self._resume, ResumeAutomaticReviewCommand(ref)),
                partial(self._finished, ref),
                partial(self._paused_review, ref),
            )
        else:
            if self._queue:
                self._queue.clear()
                self.status.emit("Blind review pending. Reopen with a local listener.")
            self._busy = False
            if self._again:
                self._again = False
                self.wake()

    def _finished(self, ref: AudioRevisionRef, result: AutomaticReviewView) -> None:
        if result.saved is not None:
            self.saved.emit(
                AudioRevisionReference(ref.take_id, ref.revision),
                present_review_summary(result.saved),
            )
            self.status.emit(f"Blind review saved for take {ref.take_id}.")
        else:
            self.status.emit("")
        self._advance()

    def _paused_review(self, ref: AudioRevisionRef, reason: str) -> None:
        self._paused.add(ref)
        self._failed(reason)

    def _failed(self, reason: str) -> None:
        self.status.emit(f"Automatic review paused. Reopen to retry. {reason}")
        self._advance()

    def request_close(self) -> bool:
        self._closing = True
        return not self._busy
