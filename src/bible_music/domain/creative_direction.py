"""How the producer shares musical decisions with the artist."""

from dataclasses import dataclass
from enum import StrEnum
from functools import cached_property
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
class FixedChoices:
    """A missing value leaves that decision to the artist."""

    structure: Optional[Structure]
    genre: Optional[str]
    prompt: Optional[str]


@dataclass(frozen=True)
class ProducerBrief:
    structure: Direction
    genre: Direction
    prompt: Direction
    latitude: Latitude = Latitude.BALANCED
    refrain: str = ""

    def __post_init__(self) -> None:
        self.require_permission(self.fixed_choices.structure)

    @cached_property
    def fixed_choices(self) -> FixedChoices:
        """Resolve once at construction, reporting genre conflicts before structure."""
        prompt = self.prompt.fixed_text
        directives: dict[str, list[tuple[str, str]]] = {"genre": [], "structure": []}
        if prompt is not None:
            for line in prompt.splitlines():
                key, separator, value = line.partition(":")
                label = key.strip().casefold()
                if separator and label in directives:
                    directives[label].append((line.strip(), value.strip()))

        genre = _resolve_choice("genre", self.genre, directives["genre"])
        form = _resolve_choice("structure", self.structure, directives["structure"])
        return FixedChoices(_fixed_structure(form), genre, prompt)

    def require_permission(self, structure: Optional[Structure]) -> None:
        match structure:
            case Structure.REFRAIN:
                if not any(c.isalnum() for c in self.refrain):
                    raise ValueError(
                        "Please authorize the words of the shared custom refrain."
                    )


def _resolve_choice(
    label: str, direction: Direction, directives: list[tuple[str, str]]
) -> Optional[str]:
    choice = direction.fixed_text
    for line, value in directives:
        if not value:
            raise ValueError(f"Supply a {label} in the fixed prompt.")
        if choice is None:
            choice = value
        elif choice.strip().casefold() != value.casefold():
            raise ValueError(
                f"The fixed {label} “{choice}” conflicts with the fixed prompt “{line}”."
            )
    return choice


def _fixed_structure(value: Optional[str]) -> Optional[Structure]:
    if value is None:
        return None
    name = value.strip().casefold()
    for option in Structure:
        if option.casefold() == name:
            return option
    raise ValueError(f"Unknown fixed structure “{value}”.")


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
        choices = self.brief.fixed_choices
        for label, fixed, proposed in (
            ("structure", choices.structure, self.structure),
            ("genre", choices.genre, self.genre),
            ("prompt", choices.prompt, self.prompt),
        ):
            if fixed is not None and fixed != proposed:
                raise ValueError(
                    f"The artist must preserve the fixed {label} verbatim."
                )
