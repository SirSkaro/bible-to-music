from dataclasses import dataclass
from enum import Enum
from uuid import uuid4

from .scripture import ScriptureRange, SongPassage


@dataclass(frozen=True)
class ArrangementRevision:
    arrangement_id: str
    revision: str


@dataclass(frozen=True)
class ScriptureEcho:
    earlier_placement: int


class ScriptureUse(Enum):
    FIRST_USE = "first_use"
    REPEAT = "repeat"


@dataclass(frozen=True)
class LyricPlacement:
    section: str
    voice: str
    source: ScriptureRange
    origin: ScriptureUse | ScriptureEcho = ScriptureUse.FIRST_USE
    overlaps_with: int | None = None

    def __post_init__(self) -> None:
        if not isinstance(self.origin, (ScriptureUse, ScriptureEcho)):
            raise TypeError("Choose an explicit Scripture origin for the placement.")


@dataclass(frozen=True)
class ExpectedWord:
    text: str
    source_word_index: int
    placement_index: int


@dataclass(frozen=True)
class Arrangement:
    """The Scripture words and ordered lyric placements for one song passage."""

    revision: ArrangementRevision
    song_passage: SongPassage
    scripture_words: tuple[str, ...]
    placements: tuple[LyricPlacement, ...]

    @classmethod
    def create(
        cls,
        revision: str,
        song_passage: SongPassage,
        scripture_words: tuple[str, ...],
        placements: tuple[LyricPlacement, ...],
    ) -> "Arrangement":
        return cls(
            ArrangementRevision(uuid4().hex, revision),
            song_passage,
            scripture_words,
            placements,
        )

    @classmethod
    def reconstitute(
        cls,
        arrangement_id: str,
        revision: str,
        song_passage: SongPassage,
        scripture_words: tuple[str, ...],
        placements: tuple[LyricPlacement, ...],
    ) -> "Arrangement":
        return cls(
            ArrangementRevision(arrangement_id, revision),
            song_passage,
            scripture_words,
            placements,
        )

    def __post_init__(self) -> None:
        scripture = self.song_passage.scripture
        if len(self.scripture_words) != scripture.stop - scripture.start:
            raise ValueError(
                "Supply one normalized word for each position in the song passage."
            )

        remaining = set(range(scripture.start, scripture.stop))
        placed: set[ScriptureRange] = set()
        for index, placement in enumerate(self.placements):
            source = placement.source
            if not scripture.contains(source):
                raise ValueError("A lyric placement must be inside its song passage.")
            self._validate_overlap(index, placement)
            origin = placement.origin
            if isinstance(origin, ScriptureEcho):
                self._validate_echo(index, origin.earlier_placement, source)
                continue
            if origin is ScriptureUse.REPEAT:
                if source not in placed:
                    raise ValueError(
                        "A repeated placement needs an earlier placement of that span."
                    )
                continue
            positions = set(range(source.start, source.stop))
            if not positions.issubset(remaining):
                raise ValueError("Reused Scripture needs an authorized repeat.")
            remaining.difference_update(positions)
            placed.add(source)
        if remaining:
            raise ValueError("Lyric placements must cover the complete song passage.")

    def _validate_echo(self, index: int, target: int, source: ScriptureRange) -> None:
        if not 0 <= target < index or not self.placements[target].source.contains(
            source
        ):
            raise ValueError("An echo needs an earlier placement containing its words.")

    def _validate_overlap(self, index: int, placement: LyricPlacement) -> None:
        overlap = placement.overlaps_with
        if overlap is None:
            return
        if index == 0 or overlap != index - 1:
            raise ValueError(
                "An overlap must name the immediately preceding placement."
            )
        previous = self.placements[overlap]
        if previous.overlaps_with is not None or previous.voice == placement.voice:
            raise ValueError("An overlap needs two placements in different voices.")

    def expected_words(self) -> tuple[ExpectedWord, ...]:
        start = self.song_passage.scripture.start
        return tuple(
            ExpectedWord(self.scripture_words[index - start], index, placement_index)
            for placement_index, placement in enumerate(self.placements)
            for index in range(placement.source.start, placement.source.stop)
        )
