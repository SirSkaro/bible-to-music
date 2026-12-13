from dataclasses import dataclass
from enum import Enum, auto


class WordEnding(Enum):
    OTHER = auto()
    SEMICOLON = auto()
    SENTENCE = auto()


@dataclass(frozen=True)
class ScriptureWord:
    """One display word with its verse and ending facts."""

    text: str
    verse: str
    ending: WordEnding = WordEnding.OTHER
    verse_end: bool = False


@dataclass(frozen=True)
class ScriptureText:
    """The producer's paste and its resolved word and verse positions."""

    translation: str
    paste: str
    words: tuple[ScriptureWord, ...]

    def __post_init__(self) -> None:
        if not self.translation.strip() or not self.paste.strip() or not self.words:
            raise ValueError(
                "A source passage needs a translation, a paste and mapped words."
            )


@dataclass(frozen=True)
class VerseReference:
    book: str
    chapter: int
    verse: int

    @property
    def label(self) -> str:
        return f"{self.book} {self.chapter}:{self.verse}"


@dataclass(frozen=True)
class ScriptureRange:
    """A nonempty half-open range of word offsets in a particular Bible edition."""

    edition: str
    start: int
    stop: int

    def __post_init__(self) -> None:
        if not 0 <= self.start < self.stop:
            raise ValueError(
                "A Scripture range needs ordered nonnegative word offsets."
            )

    def contains(self, other: "ScriptureRange") -> bool:
        return (
            self.edition == other.edition
            and self.start <= other.start
            and other.stop <= self.stop
        )


@dataclass(frozen=True)
class PassagePlanRevision:
    plan_id: str
    revision: str


@dataclass(frozen=True)
class SongPassage:
    plan_revision: PassagePlanRevision
    scripture: ScriptureRange
