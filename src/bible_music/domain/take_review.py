from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from enum import Enum, auto
from itertools import groupby, pairwise
from typing import Optional
from unicodedata import normalize
from uuid import uuid4

from .arrangement import Arrangement, ArrangementRevision, ExpectedWord
from .overlapping_lyrics import VocalAlignment, align_vocals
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
class WordTiming(TimeSpan):
    precision: TimingPrecision = TimingPrecision.PRECISE

    def __post_init__(self) -> None:
        super().__post_init__()
        if not isinstance(self.precision, TimingPrecision):
            raise ValueError("A timed word needs a timing precision.")


@dataclass(frozen=True)
class ObservedWord:
    text: str
    timing: WordTiming | None = None

    def __post_init__(self) -> None:
        if self.timing is not None and not isinstance(self.timing, WordTiming):
            raise ValueError("Supply both bounds and precision for a timed word.")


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
    voices: tuple[str, ...] = ()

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
        outcome, findings = _assess_arrangement(arrangement, observation.words)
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
    try:
        take.audio_revision(audio_revision)
    except KeyError:
        raise ValueError(
            "The review refers to a different audio revision than the take."
        ) from None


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


def _assess_arrangement(
    arrangement: Arrangement, observed: tuple[ObservedWord, ...]
) -> tuple[ReviewOutcome, tuple[Finding, ...]]:
    expected = arrangement.expected_words()
    if not any(
        placement.overlaps_with is not None for placement in arrangement.placements
    ):
        return assess_lyrics(expected, observed)
    if not observed:
        return ReviewOutcome.INCONCLUSIVE, ()
    alignment = align_vocals(
        arrangement,
        expected,
        tuple(normalize_lyric_spelling(word.text) for word in expected),
        tuple(normalize_lyric_spelling(word.text) for word in observed),
    )
    if not any(alignment.heard_matches):
        return ReviewOutcome.INCONCLUSIVE, ()
    findings = _vocal_findings(arrangement, expected, observed, alignment)
    return (_findings_outcome(findings) if findings else ReviewOutcome.MATCH), findings


def _vocal_findings(
    arrangement: Arrangement,
    expected: tuple[ExpectedWord, ...],
    observed: tuple[ObservedWord, ...],
    alignment: VocalAlignment,
) -> tuple[Finding, ...]:
    differences: list[tuple[int, Finding]] = []
    possible_sources: list[list[ExpectedWord]] = [[] for _ in observed]
    ambiguous: list[tuple[int, int, ExpectedWord]] = []
    missing: dict[tuple[int, int, str], list[ExpectedWord]] = {}
    for word, heard, skipped in zip(
        expected, alignment.heard_matches, alignment.omission_positions, strict=True
    ):
        voice = arrangement.placements[word.placement_index].voice
        for index in heard:
            possible_sources[index].append(word)
        if not heard:
            missing.setdefault((skipped[0], skipped[-1], voice), []).append(word)
        elif skipped or alignment.skippable_heard.intersection(heard):
            ambiguous.append((heard[0], heard[-1], word))

    substituted: set[int] = set()
    for gap, words in missing.items():
        first, last, voice = gap
        if _is_solo_substitution(
            arrangement, gap, missing, possible_sources, alignment.skippable_heard
        ):
            finding = _heard_difference(tuple(words), observed, first, last, (voice,))
            substituted.update(finding.observed_word_indexes)
        else:
            window = _vocal_context(observed, first, last)
            finding = Finding(tuple(words), window, voices=(voice,))
        differences.append((first, finding))
    differences.extend(_ambiguous_vocals(arrangement, observed, ambiguous))
    differences.extend(
        _extra_vocal_words(
            arrangement,
            observed,
            possible_sources,
            alignment.skippable_heard,
            substituted,
        )
    )
    return tuple(
        finding for _, finding in sorted(differences, key=lambda pair: pair[0])
    )


def _is_solo_substitution(
    arrangement: Arrangement,
    gap: tuple[int, int, str],
    missing: dict[tuple[int, int, str], list[ExpectedWord]],
    sources: list[list[ExpectedWord]],
    skippable: frozenset[int],
) -> bool:
    first, stop, _ = gap
    if first == stop or any(sources[first:stop]):
        return False
    if first - 1 in skippable or stop in skippable:
        return False
    if any(
        _overlapping_placement(arrangement, word.placement_index) is not None
        for word in missing[gap]
    ):
        return False
    # The skipped words and the entire unplanned phrase occupy the same gap.
    # Another omission could explain the phrase if it can occupy that gap too.
    return not any(
        other != gap and other[0] <= stop and first <= other[1] for other in missing
    )


def _ambiguous_vocals(
    arrangement: Arrangement,
    observed: tuple[ObservedWord, ...],
    ambiguous: list[tuple[int, int, ExpectedWord]],
) -> list[tuple[int, Finding]]:
    regions: list[tuple[int, int, list[ExpectedWord]]] = []
    for first, last, word in sorted(ambiguous, key=lambda entry: entry[0]):
        if regions and first <= regions[-1][1] + 1:
            beginning, end, words = regions[-1]
            regions[-1] = (beginning, max(end, last), [*words, word])
        else:
            regions.append((first, last, [word]))
    return [
        (
            first,
            Finding(
                tuple(
                    sorted(
                        words,
                        key=lambda word: (word.placement_index, word.source_word_index),
                    )
                ),
                _vocal_context(observed, first, last + 1)
                or _heard_window(observed[first : last + 1]),
                tuple(range(first, last + 1)),
                unresolved=True,
                voices=tuple(
                    dict.fromkeys(
                        arrangement.placements[word.placement_index].voice
                        for word in words
                    )
                ),
            ),
        )
        for first, last, words in regions
    ]


def _extra_vocal_words(
    arrangement: Arrangement,
    observed: tuple[ObservedWord, ...],
    sources: list[list[ExpectedWord]],
    skippable: frozenset[int],
    substituted: set[int],
) -> list[tuple[int, Finding]]:
    differences: list[tuple[int, Finding]] = []
    for unplanned, indexes in groupby(
        range(len(observed)),
        key=lambda index: not sources[index] and index not in substituted,
    ):
        if not unplanned:
            continue
        positions = tuple(indexes)
        first, stop = positions[0], positions[-1] + 1
        placement = _bracketing_placement(sources, first, stop)
        if (
            placement is not None
            and first - 1 not in skippable
            and stop not in skippable
            and _overlapping_placement(arrangement, placement) is None
        ):
            voices = (arrangement.placements[placement].voice,)
            differences.append(
                (first, _heard_difference((), observed, first, stop, voices))
            )
            continue
        differences.extend(
            (
                index,
                _heard_difference(
                    (),
                    observed,
                    index,
                    index + 1,
                    _voice_around_extra(arrangement, observed, index, sources),
                ),
            )
            for index in positions
        )
    return differences


def _voice_around_extra(
    arrangement: Arrangement,
    observed: tuple[ObservedWord, ...],
    index: int,
    sources: list[list[ExpectedWord]],
) -> tuple[str, ...]:
    placement = _bracketing_placement(sources, index, index + 1)
    if placement is None:
        return ()
    other = _overlapping_placement(arrangement, placement)
    if other is not None and not _outside_vocal_context(
        other, index, observed, sources
    ):
        return ()
    return (arrangement.placements[placement].voice,)


def _bracketing_placement(
    sources: list[list[ExpectedWord]], first: int, stop: int
) -> int | None:
    if not first or stop == len(sources):
        return None
    before, after = sources[first - 1], sources[stop]
    if len(before) != 1 or len(after) != 1:
        return None
    placement = before[0].placement_index
    return placement if placement == after[0].placement_index else None


def _overlapping_placement(arrangement: Arrangement, index: int) -> int | None:
    previous = arrangement.placements[index].overlaps_with
    if previous is not None:
        return previous
    return next(
        (
            other
            for other, placement in enumerate(arrangement.placements)
            if placement.overlaps_with == index
        ),
        None,
    )


def _outside_vocal_context(
    other: int,
    index: int,
    observed: tuple[ObservedWord, ...],
    sources: list[list[ExpectedWord]],
) -> bool:
    extra = observed[index].timing
    if extra is None:
        return False
    other_timings = [
        heard.timing
        for heard, candidates in zip(observed, sources, strict=True)
        if any(word.placement_index == other for word in candidates)
    ]
    if not other_timings or None in other_timings:
        return False
    spans = [timing for timing in other_timings if timing is not None]
    return (
        max(timing.end_ms for timing in spans) <= extra.start_ms
        or min(timing.start_ms for timing in spans) >= extra.end_ms
    )


def _vocal_context(
    observed: tuple[ObservedWord, ...], first: int, stop: int
) -> AuditionWindow | None:
    # Include the closest timed context on both sides when the clip has it.
    words = observed[max(first - 1, 0) : min(stop + 1, len(observed))]
    if len(words) < 2 or words[0].timing is None or words[-1].timing is None:
        return None
    timings = [word.timing for word in words if word.timing is not None]
    return AuditionWindow(
        TimeSpan(
            min(timing.start_ms for timing in timings),
            max(timing.end_ms for timing in timings),
        ),
        TimingPrecision.INFERRED,
    )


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
            findings.append(
                _heard_difference(arranged, observed, first_heard, after.observed_index)
            )
        elif arranged:
            findings.append(Finding(arranged, _omission_window(observed, first_heard)))
    return tuple(findings)


def _heard_difference(
    expected: tuple[ExpectedWord, ...],
    observed: tuple[ObservedWord, ...],
    first: int,
    stop: int,
    voices: tuple[str, ...] = (),
) -> Finding:
    return Finding(
        expected,
        _heard_window(observed[first:stop]),
        tuple(range(first, stop)),
        voices=voices,
    )


def _heard_window(words: tuple[ObservedWord, ...]) -> AuditionWindow | None:
    timings: list[WordTiming] = []
    for word in words:
        if word.timing is None:
            return None
        timings.append(word.timing)
    if any(before.end_ms > after.start_ms for before, after in pairwise(timings)):
        return None
    precision = max(
        (timing.precision for timing in timings), key=lambda value: value.value
    )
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
