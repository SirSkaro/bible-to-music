class GenerationRejected(RuntimeError):
    """The generator could not start a performance."""


class GenerationFailed(RuntimeError):
    """A performance was attempted but produced no usable recording."""
