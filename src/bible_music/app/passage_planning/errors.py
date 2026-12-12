from bible_music.domain.passage_plan import InvalidPassagePlan as InvalidPassagePlan


class PassageNotFound(LookupError):
    """The requested passage could not be resolved in the selected edition."""


class PassageStorageError(RuntimeError):
    """The workspace could not save or retrieve a passage plan."""
