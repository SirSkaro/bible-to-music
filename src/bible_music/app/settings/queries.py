from dataclasses import dataclass


@dataclass(frozen=True)
class InspectPreferencesQuery:
    """Read the choices in this workspace."""


@dataclass(frozen=True)
class InspectKeyQuery:
    """Check local configuration only."""
