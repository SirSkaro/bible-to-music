from uuid import uuid4

from bible_music.domain.blind_screening import BlindScreening
from bible_music.domain.take import AudioRevisionRef
from bible_music.domain.take_review import (
    EvidenceSource,
    ListenerObservation,
    TakeReview,
    require_review_revisions,
)

from .commands import ListenToTakeCommand, ResumeAutomaticReviewCommand
from .errors import TakeReviewInputNotFound
from .mapping.take_review_view import (
    to_pending_reviews_view,
    to_review_summary_view,
    to_take_review_view,
)
from .ports.outbound import (
    AutomaticReviewStore,
    BlindListener,
    TakeReviewLookup,
    TakeReviewStore,
    VerifiedTakeAudio,
)
from .queries import ListPendingReviewsQuery
from .views import AutomaticReviewView, PendingReviewsView, TakeReviewView


class _BlindReview:
    def __init__(
        self,
        lookup: TakeReviewLookup,
        audio: VerifiedTakeAudio,
        listener: BlindListener,
    ) -> None:
        self._lookup = lookup
        self._audio = audio
        self._listener = listener

    def assess(self, revision: AudioRevisionRef) -> TakeReview:
        try:
            take, arrangement = self._lookup.load(revision)
        except KeyError:
            raise TakeReviewInputNotFound(
                f"Take {revision.take_id!r}, audio revision {revision.revision!r}, "
                "or its arrangement is unavailable."
            ) from None
        require_review_revisions(take, arrangement, revision)
        audio = self._audio.read_audio(revision)
        provenance, words = self._listener.listen(audio, f"clip-{uuid4().hex}")
        observation = ListenerObservation(
            revision, provenance, EvidenceSource.FULL_MIX, words
        )
        return TakeReview.create(take, arrangement, observation)


class ListenToTake:
    """Request a new opinion, even when a previous listen has already succeeded."""

    def __init__(
        self,
        lookup: TakeReviewLookup,
        audio: VerifiedTakeAudio,
        listener: BlindListener,
        store: TakeReviewStore,
    ) -> None:
        self._review = _BlindReview(lookup, audio, listener)
        self._store = store

    def __call__(self, command: ListenToTakeCommand) -> TakeReviewView:
        review = self._review.assess(command.audio_revision)
        saved = self._store.save_if_absent(review)
        return to_take_review_view(BlindScreening(saved))


class ListPendingReviews:
    def __init__(self, store: AutomaticReviewStore) -> None:
        self._store = store

    def __call__(self, query: ListPendingReviewsQuery) -> PendingReviewsView:
        return to_pending_reviews_view(self._store.pending_originals())


class ResumeAutomaticReview:
    """One requested local listen per generated original. A stale wake does nothing."""

    def __init__(
        self,
        lookup: TakeReviewLookup,
        audio: VerifiedTakeAudio,
        listener: BlindListener,
        store: AutomaticReviewStore,
    ) -> None:
        self._review = _BlindReview(lookup, audio, listener)
        self._store = store

    def __call__(self, command: ResumeAutomaticReviewCommand) -> AutomaticReviewView:
        if command.audio_revision not in self._store.pending_originals():
            return AutomaticReviewView(None)
        review = self._review.assess(command.audio_revision)
        if self._store.complete_automatic_review(review):
            return AutomaticReviewView(to_review_summary_view(review))
        return AutomaticReviewView(None)
