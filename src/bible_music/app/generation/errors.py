class GenerationRejected(RuntimeError):
    """The generator could not start a performance."""


class GenerationFailed(RuntimeError):
    """A performance was attempted but produced no usable recording."""


class RegistrationFailed(RuntimeError):
    """One returned performance could not be saved."""
