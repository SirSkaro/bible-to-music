"""Choose among the legal positions the passage plan leaves open."""

from bisect import bisect_left, bisect_right
from itertools import pairwise

from bible_music.domain.scripture import ScriptureWord, WordEnding

_SPLIT_ABOVE = 100
_MIN_SIDE = 30
_PREFERENCE = (WordEnding.SENTENCE, WordEnding.SEMICOLON, WordEnding.OTHER)


class OfflineBoundaryArtist:
    def propose(
        self,
        words: tuple[ScriptureWord, ...],
        pins: frozenset[int],
        choices: frozenset[int],
    ) -> frozenset[int]:
        pending = list(pairwise((0, *sorted(pins), len(words))))
        available = sorted(choices)
        proposed: set[int] = set()
        while pending:
            start, stop = pending.pop()
            if stop - start <= _SPLIT_ABOVE:
                continue
            first = bisect_left(available, start + _MIN_SIDE)
            last = bisect_right(available, stop - _MIN_SIDE)
            candidates = available[first:last]
            if candidates:
                cut = _best_cut(words, candidates, start, stop)
                proposed.add(cut)
                pending.extend(((start, cut), (cut, stop)))
        return frozenset(proposed)


def _best_cut(
    words: tuple[ScriptureWord, ...], candidates: list[int], start: int, stop: int
) -> int:
    def preference(cut: int) -> tuple[int, int]:
        ending = words[cut - 1].ending
        return _PREFERENCE.index(ending), abs((cut - start) - (stop - cut))

    # The positions are ordered, so an exact tie favors the earlier ending.
    return min(candidates, key=preference)
