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


class BoundaryArtistUnavailable(RuntimeError):
    """The artist could not provide a song boundary proposal."""
