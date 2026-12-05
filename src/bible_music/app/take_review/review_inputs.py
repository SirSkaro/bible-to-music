"""Resolve inputs shared by the take review use cases."""

from bible_music.domain.arrangement import Arrangement
from bible_music.domain.take import AudioRevisionRef, Take
from bible_music.domain.take_review import ListenerObservation

from .errors import TakeReviewInputNotFound
from .ports.outbound import TakeReviewLookup


def _load_take_and_arrangement(
    lookup: TakeReviewLookup, revision: AudioRevisionRef
) -> tuple[Take, Arrangement]:
    try:
        return lookup.load(revision)
    except KeyError:
        raise TakeReviewInputNotFound(
            f"Take {revision.take_id!r}, audio revision {revision.revision!r}, "
            "or its arrangement is unavailable."
        ) from None


def _require_matching_observation_revision(
    revision: AudioRevisionRef, observation: ListenerObservation
) -> None:
    if revision != observation.audio_revision:
        raise ValueError("The observation belongs to a different audio revision.")
