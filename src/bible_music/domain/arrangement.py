import re
from dataclasses import dataclass
from enum import Enum
from typing import ClassVar, Optional, Union
from unicodedata import normalize
from uuid import uuid4

from .creative_direction import Structure, Treatment
from .scripture import ScriptureRange, SongPassage

# Keep contractions and hyphenated words together when comparing with a listener.
_LYRIC_WORD = re.compile(r"[^\W_]+(?:['’-][^\W_]+)*")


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
class Arrangement:
    """The Scripture words and ordered lyric placements for one song passage."""

    revision: ArrangementRevision
    song_passage: SongPassage
    scripture_words: tuple[str, ...]
    placements: tuple[Placement, ...]
    treatment: Treatment

    @classmethod
    def create(
        cls,
        revision: str,
        song_passage: SongPassage,
        scripture_words: tuple[str, ...],
        placements: tuple[Placement, ...],
        treatment: Treatment,
    ) -> "Arrangement":
        return cls(
            ArrangementRevision(uuid4().hex, revision),
            song_passage,
            scripture_words,
            placements,
            treatment,
        )

    @classmethod
    def reconstitute(
        cls,
        arrangement_id: str,
        revision: str,
        song_passage: SongPassage,
        scripture_words: tuple[str, ...],
        placements: tuple[Placement, ...],
        treatment: Treatment,
    ) -> "Arrangement":
        return cls(
            ArrangementRevision(arrangement_id, revision),
            song_passage,
            scripture_words,
            placements,
            treatment,
        )

    def __post_init__(self) -> None:
        scripture = self.song_passage.scripture
        if len(self.scripture_words) != scripture.stop - scripture.start:
            raise ValueError(
                "Supply one normalized word for each position in the song passage."
            )

        if not isinstance(self.treatment, Treatment):
            raise ValueError("An arrangement requires a treatment.")
        self._validate_coverage()
        self._validate_structure(self.treatment.structure)

    def _validate_coverage(self) -> None:
        scripture = self.song_passage.scripture
        remaining = set(range(scripture.start, scripture.stop))
        placed: set[ScriptureRange] = set()
        for index, placement in enumerate(self.placements):
            if isinstance(placement, RefrainPlacement):
                self._validate_refrain(index, placement)
                break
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
            position = min(remaining)
            word = self.scripture_words[position - scripture.start]
            raise ValueError(
                f"Lyric placements must cover the complete song passage. The arrangement is missing “{word}” at word {position + 1}."
            )

    def _validate_refrain(self, index: int, placement: RefrainPlacement) -> None:
        match self.treatment:
            case Treatment(structure=Structure.REFRAIN, brief=brief):
                match placement.section.casefold(), self.placements[index:]:
                    case "refrain", (RefrainPlacement(text=text),) if (
                        text == brief.refrain
                    ):
                        return
        raise ValueError("Only the authorized refrain can add words at the end.")

    def _validate_structure(self, structure: Structure) -> None:
        if any(not placement.voice.strip() for placement in self.placements):
            raise ValueError("Name the voice for every placement.")
        choruses = self._choruses()
        if structure in (Structure.REFRAIN, Structure.VERSE) and choruses:
            raise ValueError(f"A chorus section conflicts with {structure}.")
        match structure:
            case Structure.REFRAIN:
                if not isinstance(self.placements[-1], RefrainPlacement):
                    raise ValueError("Place the authorized refrain at the end.")
            case Structure.REPEATED:
                _require_repeated_chorus(choruses)
            case Structure.TERMINAL:
                match choruses, self.placements[-1].section.casefold():
                    case (_,), "chorus":
                        return
                raise ValueError("Arrange a single chorus at the end.")

    def _choruses(self) -> tuple[LyricPlacement, ...]:
        choruses: list[LyricPlacement] = []
        previous_section = ""
        for placement in self.placements:
            section = placement.section.casefold()
            match placement, section:
                case RefrainPlacement(), _:
                    break
                case _, "verse":
                    pass
                case LyricPlacement(origin=ScriptureEcho(target)), "chorus":
                    match previous_section, self.placements[target].section.casefold():
                        case "chorus", "chorus":
                            pass
                        case _:
                            raise ValueError("A chorus echo needs a previous chorus.")
                case LyricPlacement(), "chorus":
                    choruses.append(placement)
                case _:
                    raise ValueError("Place Scripture in a verse or chorus section.")
            previous_section = section
        return tuple(choruses)

    def placement_words(self, index: int) -> tuple[str, ...]:
        placement = self.placements[index]
        if isinstance(placement, RefrainPlacement):
            return tuple(placement.text.split())
        source = placement.source
        start = self.song_passage.scripture.start
        return self.scripture_words[source.start - start : source.stop - start]

    def _validate_echo(self, index: int, target: int, source: ScriptureRange) -> None:
        if (
            not 0 <= target < index
            or not isinstance(self.placements[target], LyricPlacement)
            or not self.placements[target].source.contains(source)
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
        words: list[ExpectedWord] = []
        for index, placement in enumerate(self.placements):
            for offset, word in enumerate(self.placement_words(index)):
                source = (
                    placement.source.start + offset
                    if isinstance(placement, LyricPlacement)
                    else None
                )
                words.extend(
                    ExpectedWord(token, source, index)
                    for token in _LYRIC_WORD.findall(normalize("NFKC", word))
                )
        return tuple(words)


def _require_repeated_chorus(choruses: tuple[LyricPlacement, ...]) -> None:
    match choruses:
        case first, *repeats if repeats:
            if all(
                (chorus.source, chorus.origin) == (first.source, ScriptureUse.REPEAT)
                for chorus in repeats
            ):
                return
    raise ValueError("A repeated chorus needs repeats of the same Scripture span.")
