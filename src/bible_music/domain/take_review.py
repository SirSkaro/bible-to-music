from collections.abc import Iterable
from dataclasses import dataclass
from enum import Enum, auto
from itertools import pairwise
from typing import Optional
from unicodedata import normalize
from uuid import uuid4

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
    omitted_words: tuple[ExpectedWord, ...]
    audition_window: AuditionWindow | None

    def __post_init__(self) -> None:
        if not self.omitted_words:
            raise ValueError("An omission finding needs at least one arranged word.")


@dataclass(frozen=True)
class TakeReview:
    review_id: str
    arrangement_revision: ArrangementRevision
    observation: ListenerObservation
    outcome: ReviewOutcome
    findings: tuple[Finding, ...]

    def __post_init__(self) -> None:
        if (self.outcome is ReviewOutcome.OMISSION) != bool(self.findings):
            raise ValueError("The review findings must agree with the outcome.")

    @property
    def audio_revision(self) -> AudioRevisionRef:
        return self.observation.audio_revision

    @classmethod
    def create(
        cls,
        take: Take,
        arrangement: Arrangement,
        observation: ListenerObservation,
    ) -> "TakeReview":
        require_review_revisions(take, arrangement, observation.audio_revision)
        review_id = uuid4().hex

        expected_words = arrangement.expected_words()
        expected = tuple(normalize_lyric_spelling(word.text) for word in expected_words)
        observed = tuple(
            normalize_lyric_spelling(word.text) for word in observation.words
        )
        if expected == observed:
            return cls(
                review_id, arrangement.revision, observation, ReviewOutcome.MATCH, ()
            )

        positions = _unique_match_positions(expected, observed)
        findings = (
            _omission_findings(expected_words, observation.words, positions)
            if positions is not None
            else ()
        )
        return cls(
            review_id,
            arrangement.revision,
            observation,
            ReviewOutcome.OMISSION if findings else ReviewOutcome.INCONCLUSIVE,
            findings,
        )

    @classmethod
    def reconstitute(
        cls,
        review_id: str,
        arrangement_revision: ArrangementRevision,
        observation: ListenerObservation,
        outcome: ReviewOutcome,
        findings: tuple[Finding, ...],
    ) -> "TakeReview":
        return cls(review_id, arrangement_revision, observation, outcome, findings)


def require_review_revisions(
    take: Take, arrangement: Arrangement, audio_revision: AudioRevisionRef
) -> None:
    """Require the audio and arrangement revisions performed by the take."""
    if take.arrangement_revision != arrangement.revision:
        raise ValueError(
            "The review needs the arrangement revision performed by the take."
        )
    if take.original_audio.ref != audio_revision:
        raise ValueError(
            "The review refers to a different audio revision than the take."
        )


def normalize_lyric_spelling(text: str) -> str:
    """Standardize Unicode forms, case and apostrophes for lyric comparison."""
    return normalize("NFKC", text).casefold().replace("’", "'")


def _unique_match_positions(
    expected: tuple[str, ...], observed: tuple[str, ...]
) -> Optional[tuple[int, ...]]:
    if not observed:
        return None
    positions = range(len(expected))
    earliest = _match_positions(expected, positions, observed)
    if earliest is None:
        return None
    latest = _match_positions(expected, reversed(positions), reversed(observed))
    # Every valid alignment lies between these two for each observed word.
    return earliest if earliest[::-1] == latest else None


def _match_positions(
    expected: tuple[str, ...], positions: Iterable[int], observed: Iterable[str]
) -> Optional[tuple[int, ...]]:
    remaining = iter(positions)
    matched: list[int] = []
    for heard in observed:
        for position in remaining:
            if expected[position] == heard:
                matched.append(position)
                break
        else:
            return None
    return tuple(matched)


def _omission_findings(
    expected: tuple[ExpectedWord, ...],
    observed: tuple[ObservedWord, ...],
    matched: tuple[int, ...],
) -> tuple[Finding, ...]:
    findings: list[Finding] = []
    boundaries = pairwise((-1, *matched, len(expected)))
    for index, (before, after) in enumerate(boundaries):
        omitted = expected[before + 1 : after]
        if omitted:
            findings.append(Finding(omitted, _audition_window(observed, index)))
    return tuple(findings)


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
