"""Each caller gets only the operations wired for one provider."""

from collections.abc import Callable

from .commands import RemoveKeyCommand, SaveKeyCommand, SupplyKeyCommand
from .errors import CredentialUnavailable
from .ports.outbound import KeyReader, KeyWriter
from .queries import InspectKeyQuery
from .views import KeyStatusView


class InspectKey:
    def __init__(self, store: KeyReader, provider: str) -> None:
        self._store = store
        self._provider = provider

    def __call__(self, query: InspectKeyQuery) -> KeyStatusView:
        return KeyStatusView(bool(self._store.read_key(self._provider)))


class SaveKey:
    def __init__(self, store: KeyWriter, provider: str) -> None:
        self._store = store
        self._provider = provider

    def __call__(self, command: SaveKeyCommand) -> KeyStatusView:
        if not command.key.strip() or not command.key.isprintable():
            raise ValueError("Enter a nonempty, single-line key.")
        self._store.save_key(self._provider, command.key)
        return KeyStatusView(True)


class RemoveKey:
    def __init__(self, store: KeyWriter, provider: str) -> None:
        self._store = store
        self._provider = provider

    def __call__(self, command: RemoveKeyCommand) -> KeyStatusView:
        self._store.remove_key(self._provider)
        return KeyStatusView(False)


class SupplyKey:
    """Deliver directly to an authentication client, keeping secrets out of views."""

    def __init__(
        self, store: KeyReader, provider: str, receive: Callable[[str], None]
    ) -> None:
        self._store = store
        self._provider = provider
        self._receive = receive

    def __call__(self, command: SupplyKeyCommand) -> KeyStatusView:
        key = self._store.read_key(self._provider)
        if not key:
            return KeyStatusView(False)
        try:
            self._receive(key)
            return KeyStatusView(True)
        except Exception:
            # A client error could include the supplied credential.
            pass
        raise CredentialUnavailable
