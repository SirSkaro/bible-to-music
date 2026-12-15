"""An artist supplies musical choices and placements against the producer's text."""

from dataclasses import dataclass

from .arrangement import Placement
from .creative_direction import Structure


@dataclass(frozen=True)
class ArtistProposal:
    structure: Structure
    genre: str
    prompt: str
    placements: tuple[Placement, ...]
