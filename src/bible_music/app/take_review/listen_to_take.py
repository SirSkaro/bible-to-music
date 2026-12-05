from uuid import uuid4

from bible_music.domain.take_review import (
    EvidenceSource,
    ListenerObservation,
    TakeReview,
    require_review_revisions,
)

from .commands import ListenToTakeCommand
from .mapping.take_review_view import to_take_review_view
from .ports.outbound import (
    BlindListener,
    TakeReviewLookup,
    TakeReviewStore,
    VerifiedTakeAudio,
)
from .review_inputs import _load_take_and_arrangement
from .views import TakeReviewView


class ListenToTake:
    def __init__(
        self,
        lookup: TakeReviewLookup,
        audio: VerifiedTakeAudio,
        listener: BlindListener,
        store: TakeReviewStore,
    ) -> None:
        self._lookup = lookup
        self._audio = audio
        self._listener = listener
        self._store = store

    def __call__(self, command: ListenToTakeCommand) -> TakeReviewView:
        revision = command.audio_revision
        take, arrangement = _load_take_and_arrangement(self._lookup, revision)
        require_review_revisions(take, arrangement, revision)
        audio = self._audio.read_audio(revision)
        review_id = uuid4().hex
        provenance, words = self._listener.listen(audio, f"clip-{review_id}")
        observation = ListenerObservation(
            revision, provenance, EvidenceSource.FULL_MIX, words
        )
        review = TakeReview.assess(review_id, take, arrangement, observation)
        return to_take_review_view(self._store.save_if_absent(review))
