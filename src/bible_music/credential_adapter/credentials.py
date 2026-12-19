"""Explicit OS stores only. Import the optional backend on first use."""

from collections.abc import Callable
from sys import platform
from typing import Optional, Protocol

from bible_music.app.settings.errors import CredentialUnavailable

_SERVICE = "Bible Music"


class Keyring(Protocol):
    def get_password(self, service: str, username: str) -> Optional[str]: ...

    def set_password(self, service: str, username: str, password: str) -> None: ...

    def delete_password(self, service: str, username: str) -> None: ...


def system_keyring() -> Keyring:
    if platform == "darwin":
        from keyring.backends.macOS import Keyring as Keychain

        return Keychain()
    if platform == "win32":
        from keyring.backends.Windows import WinVaultKeyring

        return WinVaultKeyring()
    if platform == "linux":
        from keyring.backends.SecretService import Keyring as SecretService

        return SecretService()
    raise CredentialUnavailable


class SystemCredentials:
    def __init__(self, open_store: Callable[[], Keyring]) -> None:
        self._open = open_store

    def _access[T](self, operation: Callable[[Keyring], T]) -> T:
        try:
            return operation(self._open())
        except Exception:
            # Native errors and initialization failures can include secrets.
            # Discard the original exception before crossing the adapter boundary.
            pass
        raise CredentialUnavailable

    def read_key(self, provider: str) -> Optional[str]:
        return self._access(lambda backend: backend.get_password(_SERVICE, provider))

    def save_key(self, provider: str, key: str) -> None:
        self._access(lambda backend: backend.set_password(_SERVICE, provider, key))

    def remove_key(self, provider: str) -> None:
        self._access(lambda backend: backend.delete_password(_SERVICE, provider))
