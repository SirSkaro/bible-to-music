from bible_music.domain.take import AudioRevisionRef
from bible_music.domain.take_review import ListenerObservation, TakeReview

from .mapping.take_review_view import to_take_review_view
from .ports.outbound import TakeReviewLookup
from .queries import AssessTakeQuery
from .views import TakeReviewView


class TakeReviewInputNotFound(LookupError):
    """The requested take or its arrangement revision is unavailable."""


class ReviewTake:
    def __init__(self, lookup: TakeReviewLookup) -> None:
        self._lookup = lookup

    def __call__(self, query: AssessTakeQuery) -> TakeReviewView:
        """Assess an imported take using a recorded listener observation."""
        _require_matching_revision(query.audio_revision, query.observation)
        return to_take_review_view(
            _assess_take(
                self._lookup, query.review_id, query.audio_revision, query.observation
            )
        )


def _require_matching_revision(
    revision: AudioRevisionRef, observation: ListenerObservation
) -> None:
    if revision != observation.audio_revision:
        raise ValueError("The observation belongs to a different audio revision.")


def _assess_take(
    lookup: TakeReviewLookup,
    review_id: str,
    revision: AudioRevisionRef,
    observation: ListenerObservation,
) -> TakeReview:
    try:
        take, arrangement = lookup.load(revision)
    except KeyError:
        raise TakeReviewInputNotFound(
            f"Take {revision.take_id!r}, audio revision {revision.revision!r}, "
            "or its arrangement is unavailable."
        ) from None
    return TakeReview.assess(review_id, take, arrangement, observation)
