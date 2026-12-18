from bible_music.domain.production_run import Evidence


class GenerationRejected(RuntimeError):
    """The generator could not start a performance."""


class GenerationFailed(RuntimeError):
    """A performance was attempted but produced no usable recording."""

    def __init__(self, message: str, evidence: Evidence) -> None:
        super().__init__(message)
        self.evidence = evidence


class RegistrationFailed(RuntimeError):
    """One returned performance could not be saved."""


class RecoveryFailed(RuntimeError):
    """This attempt to check or retrieve an operation was inconclusive."""


class RecordingUnavailable(RuntimeError):
    """The generator confirms that this recording is permanently unavailable."""
