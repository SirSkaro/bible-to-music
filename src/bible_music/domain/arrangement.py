from collections.abc import Sequence
from dataclasses import dataclass
from enum import Enum
from functools import cached_property
from typing import ClassVar, Optional, Union
from uuid import uuid4

from .creative_direction import Structure, Treatment
from .lyric_words import lyric_words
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
    origin: Union[ScriptureUse, ScriptureEcho] = ScriptureUse.FIRST_USE
    overlaps_with: Optional[int] = None

    def __post_init__(self) -> None:
        if not isinstance(self.origin, (ScriptureUse, ScriptureEcho)):
            raise TypeError("Choose an explicit Scripture origin for the placement.")


@dataclass(frozen=True)
class RefrainPlacement:
    section: str
    voice: str
    text: str

    overlaps_with: ClassVar[None] = None


Placement = Union[LyricPlacement, RefrainPlacement]


@dataclass(frozen=True)
class ExpectedWord:
    text: str
    source_word_index: Optional[int]
    placement_index: int


@dataclass(frozen=True)
class LyricSequence:
    """Scripture in performance order and any closing custom refrain.

    First-use spans partition the song passage by source position. They are
    disjoint and cover every position, even when performed out of source
    order. Repeats and echoes reuse covered positions. In “sing sing” an
    echo of the first word still leaves the second position uncovered.
    Count positions before splitting display words into lyric words.
    """

    song_passage: SongPassage
    scripture_words: tuple[str, ...]
    scripture_placements: tuple[LyricPlacement, ...]
    refrain: Optional[RefrainPlacement]

    @classmethod
    def for_song(
        cls,
        song: SongPassage,
        words: Sequence[str],
        placements: Sequence[Placement],
    ) -> "LyricSequence":
        lines: list[LyricPlacement] = []
        refrain = None
        for placement in placements:
            if refrain is not None:
                raise ValueError("A custom refrain must come once at the end.")
            if isinstance(placement, RefrainPlacement):
                refrain = placement
            else:
                lines.append(placement)
        return cls(song, tuple(words), tuple(lines), refrain)

    @cached_property
    def placements(self) -> tuple[Placement, ...]:
        if self.refrain is None:
            return self.scripture_placements
        return (*self.scripture_placements, self.refrain)

    def __post_init__(self) -> None:
        scripture = self.song_passage.scripture
        if len(self.scripture_words) != scripture.stop - scripture.start:
            raise ValueError(
                "Supply one normalized word for each position in the song passage."
            )
        if any(not placement.voice.strip() for placement in self.placements):
            raise ValueError("Name the voice for every placement.")
        self._validate_coverage(scripture)

    def _validate_coverage(self, scripture: ScriptureRange) -> None:
        remaining = set(range(scripture.start, scripture.stop))
        placed: set[ScriptureRange] = set()
        for index, placement in enumerate(self.scripture_placements):
            source = placement.source
            if not scripture.contains(source):
                raise ValueError("A lyric placement must be inside its song passage.")
            self._validate_overlap(index, placement)
            match placement.origin:
                case ScriptureEcho(target):
                    self._validate_echo(index, target, source)
                case ScriptureUse.REPEAT:
                    if source not in placed:
                        raise ValueError(
                            "A repeated placement needs an earlier placement of that span."
                        )
                case ScriptureUse.FIRST_USE:
                    positions = set(range(source.start, source.stop))
                    if not positions.issubset(remaining):
                        raise ValueError("Reused Scripture needs an authorized repeat.")
                    remaining.difference_update(positions)
                    placed.add(source)
        if remaining:
            position = min(remaining)
            word = self.scripture_words[position - scripture.start]
            raise ValueError(
                f"Lyric placements must cover the complete song passage. The arrangement is missing “{word}” at word {position + 1}."
            )

    def _validate_echo(self, index: int, target: int, source: ScriptureRange) -> None:
        placements = self.scripture_placements
        if not 0 <= target < index or not placements[target].source.contains(source):
            raise ValueError("An echo needs an earlier placement containing its words.")

    def _validate_overlap(self, index: int, placement: LyricPlacement) -> None:
        overlap = placement.overlaps_with
        if overlap is None:
            return
        if not index or overlap != index - 1:
            raise ValueError(
                "An overlap must name the immediately preceding placement."
            )
        previous = self.scripture_placements[overlap]
        if previous.overlaps_with is not None or previous.voice == placement.voice:
            raise ValueError("An overlap needs two placements in different voices.")

    @property
    def has_overlaps(self) -> bool:
        return any(line.overlaps_with is not None for line in self.scripture_placements)

    def overlapping_placement(self, index: int) -> Optional[int]:
        """Find the other voice from either side of an adjacent pair."""
        previous = self.placements[index].overlaps_with
        if previous is not None:
            return previous
        following = index + 1
        if (
            following < len(self.placements)
            and self.placements[following].overlaps_with == index
        ):
            return following
        return None

    def placement_words(self, index: int) -> tuple[str, ...]:
        placement = self.placements[index]
        if isinstance(placement, RefrainPlacement):
            return tuple(placement.text.split())
        source = placement.source
        start = self.song_passage.scripture.start
        return self.scripture_words[source.start - start : source.stop - start]

    def expected_words(self) -> tuple[ExpectedWord, ...]:
        words: list[ExpectedWord] = []
        for index, placement in enumerate(self.placements):
            for offset, word in enumerate(self.placement_words(index)):
                source = (
                    placement.source.start + offset
                    if isinstance(placement, LyricPlacement)
                    else None
                )
                words.extend(
                    ExpectedWord(token, source, index) for token in lyric_words(word)
                )
        return tuple(words)


@dataclass(frozen=True)
class Arrangement:
    """The expected performance of one song passage under its chosen treatment."""

    revision: ArrangementRevision
    lyrics: LyricSequence
    treatment: Treatment

    @classmethod
    def create(
        cls,
        revision: str,
        song_passage: SongPassage,
        scripture_words: Sequence[str],
        placements: Sequence[Placement],
        treatment: Treatment,
    ) -> "Arrangement":
        return cls(
            ArrangementRevision(uuid4().hex, revision),
            LyricSequence.for_song(song_passage, scripture_words, placements),
            treatment,
        )

    @classmethod
    def reconstitute(
        cls,
        arrangement_id: str,
        revision: str,
        song_passage: SongPassage,
        scripture_words: Sequence[str],
        placements: Sequence[Placement],
        treatment: Treatment,
    ) -> "Arrangement":
        return cls(
            ArrangementRevision(arrangement_id, revision),
            LyricSequence.for_song(song_passage, scripture_words, placements),
            treatment,
        )

    def __post_init__(self) -> None:
        if not isinstance(self.treatment, Treatment):
            raise ValueError("An arrangement requires a treatment.")
        _require_refrain_permission(self.treatment, self.lyrics.refrain)
        _require_musical_form(
            self.treatment.structure, self.lyrics.scripture_placements
        )

    @property
    def song_passage(self) -> SongPassage:
        return self.lyrics.song_passage

    @property
    def scripture_words(self) -> tuple[str, ...]:
        return self.lyrics.scripture_words

    @property
    def placements(self) -> tuple[Placement, ...]:
        return self.lyrics.placements

    def placement_words(self, index: int) -> tuple[str, ...]:
        return self.lyrics.placement_words(index)

    def expected_words(self) -> tuple[ExpectedWord, ...]:
        return self.lyrics.expected_words()


def _require_refrain_permission(
    treatment: Treatment, refrain: Optional[RefrainPlacement]
) -> None:
    match treatment.structure, refrain:
        case Structure.REFRAIN, None:
            raise ValueError("Place the authorized refrain at the end.")
        case _, None:
            return
        case Structure.REFRAIN, RefrainPlacement(section=section, text=text) if (
            section.casefold() == "refrain" and text == treatment.brief.refrain
        ):
            return
    raise ValueError("Only the authorized refrain can add words at the end.")


def _require_musical_form(
    structure: Structure, placements: tuple[LyricPlacement, ...]
) -> None:
    choruses = _choruses(placements)
    match structure:
        case Structure.REFRAIN | Structure.VERSE:
            if choruses:
                raise ValueError(f"A chorus section conflicts with {structure}.")
        case Structure.REPEATED:
            _require_repeated_chorus(choruses)
        case Structure.TERMINAL:
            match choruses, placements[-1].section.casefold():
                case (_,), "chorus":
                    return
            raise ValueError("Arrange a single chorus at the end.")


def _choruses(placements: tuple[LyricPlacement, ...]) -> tuple[LyricPlacement, ...]:
    choruses: list[LyricPlacement] = []
    previous_section = ""
    for placement in placements:
        section = placement.section.casefold()
        match section, placement.origin:
            case "verse", _:
                pass
            case "chorus", ScriptureEcho(target):
                match previous_section, placements[target].section.casefold():
                    case "chorus", "chorus":
                        pass
                    case _:
                        raise ValueError("A chorus echo needs a previous chorus.")
            case "chorus", _:
                choruses.append(placement)
            case _:
                raise ValueError("Place Scripture in a verse or chorus section.")
        previous_section = section
    return tuple(choruses)


def _require_repeated_chorus(choruses: tuple[LyricPlacement, ...]) -> None:
    match choruses:
        case first, *repeats if repeats:
            if all(
                (chorus.source, chorus.origin) == (first.source, ScriptureUse.REPEAT)
                for chorus in repeats
            ):
                return
    raise ValueError("A repeated chorus needs repeats of the same Scripture span.")
