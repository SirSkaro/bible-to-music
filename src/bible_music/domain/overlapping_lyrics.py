"""Find equally supported word matches while keeping each vocal line in order."""

from collections.abc import Iterator
from dataclasses import dataclass
from itertools import product

from .arrangement import ExpectedWord, LyricSequence


@dataclass(frozen=True)
class _Step:
    next_position: int
    expected_index: int


@dataclass(frozen=True)
class VocalAlignment:
    heard_matches: tuple[tuple[int, ...], ...]
    omission_positions: tuple[tuple[int, ...], ...]
    skippable_heard: frozenset[int]


@dataclass
class _AlignmentPaths:
    reachable: list[set[int]]
    matches: list[set[int]]
    omissions: list[set[int]]
    skippable_heard: set[int]


def _vocal_steps(
    lyrics: LyricSequence, words: tuple[ExpectedWord, ...]
) -> tuple[tuple[_Step, ...], ...]:
    lines: list[list[int]] = [[] for _ in lyrics.placements]
    for position, word in enumerate(words):
        lines[word.placement_index].append(position)

    steps: list[tuple[_Step, ...]] = []
    placements = iter(enumerate(lines))
    for index, line in placements:
        if lyrics.overlapping_placement(index) is not None:
            _, backing = next(placements)
            steps.extend(_overlap_steps(len(steps), line, backing))
        else:
            steps.extend(
                (_Step(position + 1, word),)
                for position, word in enumerate(line, start=len(steps))
            )
    return (*steps, ())


def _overlap_steps(
    start: int, first: list[int], second: list[int]
) -> Iterator[tuple[_Step, ...]]:
    # A position records how many words have been consumed in each voice.
    width = len(second) + 1
    for row, column in product(range(len(first) + 1), range(width)):
        position = start + row * width + column
        choices = []
        if row < len(first):
            choices.append(_Step(position + width, first[row]))
        if column < len(second):
            choices.append(_Step(position + 1, second[column]))
        if choices:
            yield tuple(choices)


def align_vocals(
    lyrics: LyricSequence,
    words: tuple[ExpectedWord, ...],
    expected: tuple[str, ...],
    heard: tuple[str, ...],
) -> VocalAlignment:
    """Find possible matches across all best alignments of the supplied lyrics.

    Each overlapping pair preserves order within each voice. For lines of
    m and n words, choosing the m slots of the first voice gives C(m+n, m)
    interleavings of occurrences. Two words each give six. Equal spellings
    can make different interleavings sound alike.

    Each heard word matches at most once per alignment. Two voices can both
    list the same heard word as a possible match in different alignments.
    """
    steps = _vocal_steps(lyrics, words)
    # The score counts exact lyric matches. Word skips let us explain differences
    # without forcing a word in the mix to count for more than one placement.
    remaining = _suffix_scores(steps, expected, heard)
    paths = _AlignmentPaths(
        [set() for _ in steps],
        [set() for _ in expected],
        [set() for _ in expected],
        set(),
    )
    paths.reachable[0].add(0)
    for position, choices in enumerate(steps):
        # Skipping an observed word can make the next column reachable in this row.
        for observed in range(len(heard) + 1):
            if observed not in paths.reachable[position]:
                continue
            _record_optimal_steps(
                position,
                observed,
                choices,
                expected,
                heard,
                remaining,
                paths,
            )
    return VocalAlignment(
        tuple(tuple(sorted(indexes)) for indexes in paths.matches),
        tuple(tuple(sorted(indexes)) for indexes in paths.omissions),
        frozenset(paths.skippable_heard),
    )


def _suffix_scores(
    steps: tuple[tuple[_Step, ...], ...],
    expected: tuple[str, ...],
    heard: tuple[str, ...],
) -> list[list[int]]:
    scores = [[0] * (len(heard) + 1) for _ in steps]
    for position in reversed(range(len(steps) - 1)):
        for observed in reversed(range(len(heard))):
            best = scores[position][observed + 1]
            for step in steps[position]:
                following = scores[step.next_position]
                best = max(best, following[observed])
                if expected[step.expected_index] == heard[observed]:
                    best = max(best, 1 + following[observed + 1])
            scores[position][observed] = best
    return scores


def _record_optimal_steps(
    position: int,
    observed: int,
    choices: tuple[_Step, ...],
    expected: tuple[str, ...],
    heard: tuple[str, ...],
    remaining: list[list[int]],
    paths: _AlignmentPaths,
) -> None:
    score = remaining[position][observed]
    has_heard = observed < len(heard)
    if has_heard and remaining[position][observed + 1] == score:
        paths.reachable[position].add(observed + 1)
        paths.skippable_heard.add(observed)
    for step in choices:
        following = remaining[step.next_position]
        index = step.expected_index
        if following[observed] == score:
            paths.reachable[step.next_position].add(observed)
            paths.omissions[index].add(observed)
        if (
            has_heard
            and expected[index] == heard[observed]
            and 1 + following[observed + 1] == score
        ):
            paths.reachable[step.next_position].add(observed + 1)
            paths.matches[index].add(observed)
