from dataclasses import dataclass, field

from bible_music.domain.generation_request import GeneratorIdentity


@dataclass(frozen=True)
class SelectGeneratorCommand:
    generator: GeneratorIdentity


@dataclass(frozen=True)
class SaveKeyCommand:
    key: str = field(repr=False)


@dataclass(frozen=True)
class RemoveKeyCommand:
    """Remove the configured provider's global key."""


@dataclass(frozen=True)
class SupplyKeyCommand:
    """Pass the current key to the bound provider's authentication client."""
