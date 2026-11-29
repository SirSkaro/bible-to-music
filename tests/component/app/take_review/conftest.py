from collections.abc import Mapping
from dataclasses import replace

import pytest

from bible_music.app.take_review.ports.outbound import TakeReviewLookup
from bible_music.app.take_review.queries import AssessTakeQuery
from bible_music.domain.arrangement import (
    Arrangement,
    ArrangementRevision,
    LyricPlacement,
)
from bible_music.domain.scripture import (
    PassagePlanRevision,
    ScriptureRange,
    SongPassage,
)
from bible_music.domain.take import AudioRevisionRef, Take
from bible_music.domain.take_review import (
    EvidenceSource,
    ListenerObservation,
    ObservedWord,
    TimeSpan,
)


class InMemoryTakeReview:
    """Read imported takes and their exact arrangement revisions from memory."""

    def __init__(
        self,
        takes: Mapping[AudioRevisionRef, Take],
        arrangements: Mapping[ArrangementRevision, Arrangement],
    ) -> None:
        self._takes = dict(takes)
        self._arrangements = dict(arrangements)

    def load(self, audio_revision: AudioRevisionRef) -> tuple[Take, Arrangement]:
        take = self._takes[audio_revision]
        return take, self._arrangements[take.arrangement_revision]


@pytest.fixture
def replayed_take() -> tuple[TakeReviewLookup, AssessTakeQuery]:
    song = SongPassage(
        PassagePlanRevision("plan", "1"), ScriptureRange("synthetic", 10, 16)
    )
    lead = LyricPlacement("verse", "lead", ScriptureRange("synthetic", 10, 14))
    chorus = LyricPlacement("chorus", "lead", ScriptureRange("synthetic", 14, 16))
    arrangement = Arrangement(
        ArrangementRevision("arrangement", "1"),
        song,
        ("we", "sing", "with", "joy", "give", "thanks"),
        (
            lead,
            chorus,
            LyricPlacement("final chorus", "lead", chorus.source, repeat=True),
        ),
    )
    take = Take(arrangement.revision, AudioRevisionRef("imported-take", "original"))
    observation = ListenerObservation(
        take.original_audio,
        "recorded listener",
        EvidenceSource.FULL_MIX,
        (
            ObservedWord("we"),
            ObservedWord("sing", TimeSpan(220, 560)),
            ObservedWord("joy", TimeSpan(790, 1100)),
            ObservedWord("give"),
            ObservedWord("thanks"),
            ObservedWord("give"),
            ObservedWord("thanks"),
        ),
    )

    lookup = InMemoryTakeReview(
        {take.original_audio: take}, {arrangement.revision: arrangement}
    )
    return lookup, AssessTakeQuery(
        "offline-review", replace(take.original_audio), observation
    )
