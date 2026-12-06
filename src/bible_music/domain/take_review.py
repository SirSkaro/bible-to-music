from dataclasses import dataclass
from enum import Enum, auto
from typing import Optional
from unicodedata import normalize

from .arrangement import Arrangement, ArrangementRevision, ExpectedWord
from .take import AudioRevisionRef, Take


class EvidenceSource(Enum):
    FULL_MIX = auto()
    ISOLATED_VOCAL = auto()


class TimingPrecision(Enum):
    PRECISE = auto()
    APPROXIMATE = auto()
    INFERRED = auto()


class ReviewOutcome(Enum):
    MATCH = auto()
    OMISSION = auto()
    INCONCLUSIVE = auto()


class ReviewReuseConflict(Enum):
    ARRANGEMENT_REVISION = auto()
    OBSERVATION = auto()
    ARRANGEMENT_CONTENT = auto()
    UNVERIFIED_ARRANGEMENT = auto()


@dataclass(frozen=True)
class TimeSpan:
    start_ms: int
    end_ms: int

    def __post_init__(self) -> None:
        if not 0 <= self.start_ms < self.end_ms:
            raise ValueError("A time span needs ordered nonnegative bounds.")


@dataclass(frozen=True)
class ObservedWord:
    """A reported word. Precision describes its timing when present."""

    text: str
    timing: TimeSpan | None = None
    precision: TimingPrecision = TimingPrecision.PRECISE


@dataclass(frozen=True)
class ListenerObservation:
    audio_revision: AudioRevisionRef
    listener: str
    source: EvidenceSource
    words: tuple[ObservedWord, ...]


@dataclass(frozen=True)
class AuditionWindow:
    timing: TimeSpan
    precision: TimingPrecision


@dataclass(frozen=True)
class Finding:
    omitted_word: ExpectedWord
    audition_window: AuditionWindow | None


@dataclass(frozen=True)
class TakeReview:
    review_id: str
    arrangement_revision: ArrangementRevision
    observation: ListenerObservation
    outcome: ReviewOutcome
    findings: tuple[Finding, ...]
    arrangement_digest: str | None = None

    @property
    def audio_revision(self) -> AudioRevisionRef:
        return self.observation.audio_revision

    def reuse_conflict(
        self,
        arrangement_revision: ArrangementRevision,
        observation: ListenerObservation,
        arrangement_digest: str | None,
    ) -> Optional[ReviewReuseConflict]:
        """Identify a change to the inputs bound to this review ID."""
        if self.arrangement_revision != arrangement_revision:
            return ReviewReuseConflict.ARRANGEMENT_REVISION
        if self.observation != observation:
            return ReviewReuseConflict.OBSERVATION
        if self.arrangement_digest is None:
            return ReviewReuseConflict.UNVERIFIED_ARRANGEMENT
        if self.arrangement_digest != arrangement_digest:
            return ReviewReuseConflict.ARRANGEMENT_CONTENT
        return None

    @classmethod
    def assess(
        cls,
        review_id: str,
        take: Take,
        arrangement: Arrangement,
        observation: ListenerObservation,
    ) -> "TakeReview":
        require_review_revisions(take, arrangement, observation.audio_revision)

        expected_words = arrangement.expected_words()
        expected = tuple(normalize_lyric_spelling(word.text) for word in expected_words)
        observed = tuple(
            normalize_lyric_spelling(word.text) for word in observation.words
        )
        findings: tuple[Finding, ...] = ()
        if expected == observed:
            outcome = ReviewOutcome.MATCH
        elif (index := _omission_index(expected, observed)) is None:
            outcome = ReviewOutcome.INCONCLUSIVE
        else:
            outcome = ReviewOutcome.OMISSION
            findings = (
                Finding(
                    expected_words[index], _audition_window(observation.words, index)
                ),
            )
        return cls(
            review_id,
            arrangement.revision,
            observation,
            outcome,
            findings,
            arrangement.content_digest(),
        )


def require_review_revisions(
    take: Take, arrangement: Arrangement, audio_revision: AudioRevisionRef
) -> None:
    """Require the audio and arrangement revisions performed by the take."""
    if take.arrangement_revision != arrangement.revision:
        raise ValueError(
            "The review needs the arrangement revision performed by the take."
        )
    if take.original_audio != audio_revision:
        raise ValueError(
            "The review refers to a different audio revision than the take."
        )


def normalize_lyric_spelling(text: str) -> str:
    """Standardize Unicode forms, case and apostrophes for lyric comparison."""
    return normalize("NFKC", text).casefold().replace("’", "'")


def _omission_index(
    expected: tuple[str, ...], observed: tuple[str, ...]
) -> Optional[int]:
    if len(expected) != len(observed) + 1:
        return None
    index = next(
        (
            i
            for i, (wanted, heard) in enumerate(zip(expected, observed, strict=False))
            if wanted != heard
        ),
        len(observed),
    )
    if expected[index + 1 :] != observed[index:]:
        return None
    if index and expected[index - 1] == expected[index]:
        # Any word in this run of identical words could have been omitted.
        return None
    return index


def _audition_window(
    words: tuple[ObservedWord, ...], index: int
) -> Optional[AuditionWindow]:
    if index in (0, len(words)):
        return None
    before = words[index - 1].timing
    after = words[index].timing
    if before is None or after is None or before.end_ms > after.start_ms:
        return None
    return AuditionWindow(
        TimeSpan(before.start_ms, after.end_ms), TimingPrecision.INFERRED
    )
