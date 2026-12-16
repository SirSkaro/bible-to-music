"""Review a registered take against recorded full-mix evidence."""

from bible_music.domain.arrangement import Arrangement
from bible_music.domain.take import Take
from bible_music.domain.take_review import (
    EvidenceSource,
    ListenerObservation,
    ObservedWord,
    TakeReview,
)


def assess_words(
    arrangement: Arrangement, words: tuple[ObservedWord, ...]
) -> TakeReview:
    take = Take.create(arrangement.revision, "f" * 64)
    observation = ListenerObservation(
        take.original_audio.ref, "listener", EvidenceSource.FULL_MIX, words
    )
    return TakeReview.create(take, arrangement, observation)
