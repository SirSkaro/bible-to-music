from typing import Optional, Protocol

from bible_music.domain.generation_request import GeneratorIdentity


class WorkspacePreferences(Protocol):
    def preferred_generator(self) -> Optional[GeneratorIdentity]: ...

    def save_preference(self, generator: GeneratorIdentity) -> None: ...


class KeyReader(Protocol):
    def read_key(self, provider: str) -> Optional[str]: ...


class KeyWriter(Protocol):
    def save_key(self, provider: str, key: str) -> None: ...

    def remove_key(self, provider: str) -> None: ...
