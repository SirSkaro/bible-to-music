class PreferenceError(RuntimeError):
    """The workspace preference is inaccessible."""


class CredentialUnavailable(RuntimeError):
    """The OS credential store could not complete the requested operation."""
