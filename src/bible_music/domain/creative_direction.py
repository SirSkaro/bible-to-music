"""How the producer shares musical decisions with the artist."""

from dataclasses import dataclass
from enum import StrEnum
from typing import Optional


class Authority(StrEnum):
    FIXED = "Fixed"
    GUIDED = "Guided"
    DELEGATED = "Delegated"


class Latitude(StrEnum):
    NARROW = "Narrow"
    BALANCED = "Balanced"
    WIDE = "Wide"


class Structure(StrEnum):
    VERSE = "Verse only"
    TERMINAL = "Single terminal chorus"
    REPEATED = "Repeated Scripture chorus"
    REFRAIN = "Shared custom refrain"


@dataclass(frozen=True)
class Direction:
    authority: Authority
    text: str = ""

    def __post_init__(self) -> None:
        if not isinstance(self.authority, Authority):
            raise ValueError("Choose creative authority for this direction.")
        match self.authority:
            case Authority.DELEGATED:
                if self.text:
                    raise ValueError("Clear the direction to delegate the choice.")
            case _:
                if not self.text.strip():
                    raise ValueError("Enter a direction or delegate the choice.")

    @property
    def fixed_text(self) -> Optional[str]:
        match self.authority:
            case Authority.FIXED:
                return self.text
            case _:
                return None


@dataclass(frozen=True)
class ProducerBrief:
    structure: Direction
    genre: Direction
    prompt: Direction
    latitude: Latitude = Latitude.BALANCED
    refrain: str = ""

    def __post_init__(self) -> None:
        # Check both decisions before asking the artist for any proposals.
        self._fixed("Genre", self.genre)
        self.require_permission(self.fixed_structure)

    def require_permission(self, structure: Optional[Structure]) -> None:
        match structure:
            case Structure.REFRAIN:
                if not any(c.isalnum() for c in self.refrain):
                    raise ValueError(
                        "Please authorize the words of the shared custom refrain."
                    )

    @property
    def fixed_genre(self) -> Optional[str]:
        return self._fixed("Genre", self.genre)

    @property
    def fixed_structure(self) -> Optional[Structure]:
        value = self._fixed("Structure", self.structure)
        if value is None:
            return None
        for option in Structure:
            if option.casefold() == value.strip().casefold():
                return option
        raise ValueError(f"Unknown fixed structure “{value}”.")

    def _fixed(self, label: str, direction: Direction) -> Optional[str]:
        choice = direction.fixed_text
        prompt = self.prompt.fixed_text
        if prompt is None:
            return choice
        for line in prompt.splitlines():
            key, separator, value = line.partition(":")
            if not separator or key.strip().casefold() != label.casefold():
                continue
            value = value.strip()
            if not value:
                raise ValueError(f"Supply a {label.lower()} in the fixed prompt.")
            if choice is not None and choice.strip().casefold() != value.casefold():
                raise ValueError(
                    f"The fixed {label.lower()} “{choice}” conflicts with the fixed prompt “{line.strip()}”."
                )
            choice = choice or value
        return choice


@dataclass(frozen=True)
class Treatment:
    brief: ProducerBrief
    structure: Structure
    genre: str
    prompt: str

    def __post_init__(self) -> None:
        if not isinstance(self.structure, Structure):
            raise ValueError("Choose a supported structure.")
        self.brief.require_permission(self.structure)
        if not self.genre.strip() or not self.prompt.strip():
            raise ValueError("The artist must supply both a genre and a prompt.")
        structure = self.brief.fixed_structure
        genre = self.brief.fixed_genre
        prompt = self.brief.prompt.fixed_text
        for label, fixed, proposed in (
            ("structure", structure, self.structure),
            ("genre", genre, self.genre),
            ("prompt", prompt, self.prompt),
        ):
            if fixed is not None and fixed != proposed:
                raise ValueError(
                    f"The artist must preserve the fixed {label} verbatim."
                )
