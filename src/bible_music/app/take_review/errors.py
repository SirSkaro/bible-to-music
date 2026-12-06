class TakeReviewInputNotFound(LookupError):
    """The requested take or its arrangement revision is unavailable."""


class TakeReviewStorageError(RuntimeError):
    """A registered take or saved take review could not be read or written."""
