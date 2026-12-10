from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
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
    LYRIC_DIFFERENCES = auto()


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
    expected_words: tuple[ExpectedWord, ...]
    audition_window: AuditionWindow | None
    observed_word_indexes: tuple[int, ...] = ()
    unresolved: bool = False

    def __post_init__(self) -> None:
        if not (self.expected_words or self.observed_word_indexes):
            raise ValueError("A finding needs arranged or observed words.")
        if self.unresolved and not (self.expected_words and self.observed_word_indexes):
            raise ValueError("An unresolved finding needs arranged and observed words.")
        if any(
            after != before + 1
            for before, after in pairwise(self.observed_word_indexes)
        ):
            raise ValueError("A finding's observed words must be contiguous.")


@dataclass(frozen=True)
class TakeReview:
    review_id: str
    arrangement_revision: ArrangementRevision
    observation: ListenerObservation
    outcome: ReviewOutcome
    findings: tuple[Finding, ...]
    created_at: datetime

    def __post_init__(self) -> None:
        created_at = self.created_at
        if not isinstance(created_at, datetime) or created_at.utcoffset() != timedelta(
            0
        ):
            raise ValueError("The review creation date must be in UTC.")
        if self.findings and self.outcome is not _findings_outcome(self.findings):
            raise ValueError("The review findings must agree with the outcome.")
        if not self.findings and self.outcome in (
            ReviewOutcome.OMISSION,
            ReviewOutcome.LYRIC_DIFFERENCES,
        ):
            raise ValueError("The review findings must agree with the outcome.")
        observation_positions = range(len(self.observation.words))
        if any(
            index not in observation_positions
            for finding in self.findings
            for index in finding.observed_word_indexes
        ):
            raise ValueError("A finding must refer to words in the review observation.")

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
        outcome, findings = assess_lyrics(
            arrangement.expected_words(), observation.words
        )
        return cls(
            uuid4().hex,
            arrangement.revision,
            observation,
            outcome,
            findings,
            created_at=datetime.now(UTC),
        )

    @classmethod
    def reconstitute(
        cls,
        review_id: str,
        arrangement_revision: ArrangementRevision,
        observation: ListenerObservation,
        outcome: ReviewOutcome,
        findings: tuple[Finding, ...],
        *,
        created_at: datetime,
    ) -> "TakeReview":
        return cls(
            review_id, arrangement_revision, observation, outcome, findings, created_at
        )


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


def assess_lyrics(
    expected_words: tuple[ExpectedWord, ...], observed_words: tuple[ObservedWord, ...]
) -> tuple[ReviewOutcome, tuple[Finding, ...]]:
    """Assess arranged lyrics against recorded words and their timings."""
    expected = tuple(normalize_lyric_spelling(word.text) for word in expected_words)
    observed = tuple(normalize_lyric_spelling(word.text) for word in observed_words)
    if expected == observed:
        return ReviewOutcome.MATCH, ()

    matches = _unambiguous_matches(expected, observed)
    findings = _lyric_findings(expected_words, observed_words, matches)
    return _findings_outcome(findings), findings


def normalize_lyric_spelling(text: str) -> str:
    """Standardize Unicode forms, case and apostrophes for lyric comparison."""
    return normalize("NFKC", text).casefold().replace("’", "'")


def _match_lengths(
    expected: tuple[str, ...], observed: tuple[str, ...]
) -> list[list[int]]:
    """Count the most unchanged words shared by each pair of prefixes."""
    lengths = [[0] * (len(observed) + 1)]
    for word in expected:
        previous = lengths[-1]
        current = [0]
        for index, heard in enumerate(observed):
            length = (
                previous[index] + 1
                if word == heard
                else max(previous[index + 1], current[index])
            )
            current.append(length)
        lengths.append(current)
    return lengths


@dataclass(frozen=True)
class _MatchedWord:
    rank: int
    expected_index: int
    observed_index: int


def _unambiguous_matches(
    expected: tuple[str, ...], observed: tuple[str, ...]
) -> tuple[_MatchedWord, ...]:
    """Keep the word pairs appearing in every longest ordered match."""
    prefixes = _match_lengths(expected, observed)
    longest = prefixes[-1][-1]
    if not longest:
        return ()
    suffixes = _match_lengths(expected[::-1], observed[::-1])
    candidates: dict[int, _MatchedWord] = {}
    ambiguous_ranks: set[int] = set()
    for position, word in enumerate(expected):
        for index, heard in enumerate(observed):
            if word != heard:
                continue
            before = prefixes[position][index]
            after = suffixes[-position - 2][-index - 2]
            # Every pair in an optimal alignment has enough unchanged words
            # on either side to attain that alignment's full length.
            if before + 1 + after == longest:
                if before in candidates:
                    ambiguous_ranks.add(before)
                candidates[before] = _MatchedWord(before, position, index)
    matches = tuple(
        candidates[rank] for rank in range(longest) if rank not in ambiguous_ranks
    )
    if not matches:
        return ()
    return (
        _MatchedWord(-1, -1, -1),
        *matches,
        _MatchedWord(longest, len(expected), len(observed)),
    )


def _findings_outcome(findings: tuple[Finding, ...]) -> ReviewOutcome:
    if any(finding.unresolved for finding in findings):
        return ReviewOutcome.INCONCLUSIVE
    if any(finding.observed_word_indexes for finding in findings):
        return ReviewOutcome.LYRIC_DIFFERENCES
    return ReviewOutcome.OMISSION if findings else ReviewOutcome.INCONCLUSIVE


def _lyric_findings(
    expected: tuple[ExpectedWord, ...],
    observed: tuple[ObservedWord, ...],
    matches: tuple[_MatchedWord, ...],
) -> tuple[Finding, ...]:
    findings: list[Finding] = []
    for before, after in pairwise(matches):
        arranged = expected[before.expected_index + 1 : after.expected_index]
        first_heard = before.observed_index + 1
        heard = observed[first_heard : after.observed_index]
        heard_indexes = tuple(range(first_heard, after.observed_index))
        if after.rank > before.rank + 1:
            findings.append(Finding(arranged, None, heard_indexes, unresolved=True))
        elif heard:
            findings.append(Finding(arranged, _heard_window(heard), heard_indexes))
        elif arranged:
            findings.append(Finding(arranged, _omission_window(observed, first_heard)))
    return tuple(findings)


def _heard_window(words: tuple[ObservedWord, ...]) -> AuditionWindow | None:
    timings: list[TimeSpan] = []
    for word in words:
        if word.timing is None:
            return None
        timings.append(word.timing)
    if any(before.end_ms > after.start_ms for before, after in pairwise(timings)):
        return None
    precision = max((word.precision for word in words), key=lambda value: value.value)
    return AuditionWindow(TimeSpan(timings[0].start_ms, timings[-1].end_ms), precision)


def _omission_window(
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
