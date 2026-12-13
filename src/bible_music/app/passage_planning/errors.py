from bible_music.domain.passage_plan import InvalidPassagePlan as InvalidPassagePlan
from bible_music.domain.scripture_parsing import (
    InvalidScripturePaste as InvalidScripturePaste,
)


class PassageNotFound(LookupError):
    """The requested passage could not be resolved in the reference index."""


class PassageStorageError(RuntimeError):
    """The workspace could not save or retrieve a passage plan."""
