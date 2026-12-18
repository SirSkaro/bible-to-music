from bible_music.domain.passage_plan import InvalidPassagePlan as InvalidPassagePlan
from bible_music.domain.scripture_parsing import (
    InvalidScripturePaste as InvalidScripturePaste,
)


class PassageNotFound(LookupError):
    """The requested passage could not be resolved in the reference index."""


class PassagePlanNotFound(LookupError):
    """The requested saved passage plan revision is unavailable."""


class InvalidSourceEndpoint(ValueError):
    """The selected source endpoint cannot be resolved in the supplied text."""


class PassageStorageError(RuntimeError):
    """The workspace could not read or change saved passage plans."""


class OutstandingGeneration(PassageStorageError):
    """The plan must remain available for generation recovery."""

    def __init__(self, source_start: int) -> None:
        super().__init__("This passage plan is needed for outstanding generation.")
        self.source_start = source_start


class BoundaryArtistUnavailable(RuntimeError):
    """The artist could not provide a song boundary proposal."""
