class TakeReviewInputNotFound(LookupError):
    """The requested take or its arrangement revision is unavailable."""


class TakeAudioUnavailable(LookupError):
    """The requested audio revision has no readable, verified WAV."""


class TakeReviewStorageError(RuntimeError):
    """A registered take or saved take review could not be read or written."""


class RecordingLimitReached(TakeReviewStorageError):
    """The workspace is at or above its recording limit."""
