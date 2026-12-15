from collections.abc import Mapping
from hashlib import sha256

import pytest

from bible_music.app.take_review.ports.outbound import TakeReviewLookup
from bible_music.domain.arrangement import (
    Arrangement,
    ArrangementRevision,
    LyricPlacement,
    ScriptureUse,
)
from bible_music.domain.scripture import (
    PassagePlanRevision,
    ScriptureRange,
    SongPassage,
)
from bible_music.domain.take import AudioRevision, AudioRevisionRef, Take
from bible_music.domain.take_review import (
    EvidenceSource,
    ListenerObservation,
    ObservedWord,
    WordTiming,
)
from tests.fixtures.treatments import REPEATED_CHORUS


class InMemoryTakeReview:
    """Read registered takes and their exact arrangement revisions from memory."""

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
def registered_take() -> tuple[TakeReviewLookup, ListenerObservation]:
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
            LyricPlacement("chorus", "lead", chorus.source, origin=ScriptureUse.REPEAT),
        ),
        REPEATED_CHORUS,
    )
    revision = AudioRevisionRef("registered-take", "original")
    take = Take(
        arrangement.revision, AudioRevision(revision, sha256(b"full mix").hexdigest())
    )
    observation = ListenerObservation(
        revision,
        "recorded listener",
        EvidenceSource.FULL_MIX,
        (
            ObservedWord("we"),
            ObservedWord("sing", WordTiming(220, 560)),
            ObservedWord("joy", WordTiming(790, 1100)),
            ObservedWord("give"),
            ObservedWord("thanks"),
            ObservedWord("give"),
            ObservedWord("thanks"),
        ),
    )

    lookup = InMemoryTakeReview({revision: take}, {arrangement.revision: arrangement})
    return lookup, observation
