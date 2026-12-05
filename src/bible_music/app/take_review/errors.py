class TakeReviewInputNotFound(LookupError):
    """The requested take or its arrangement revision is unavailable."""


class TakeReviewStorageError(RuntimeError):
    """A saved take review could not be read or written."""
