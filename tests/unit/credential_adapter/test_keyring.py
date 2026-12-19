from secrets import token_hex
from traceback import format_exception
from unittest.mock import Mock

import pytest

from bible_music.app.settings.errors import CredentialUnavailable
from bible_music.credential_adapter.credentials import SystemCredentials, system_keyring

pytestmark = [pytest.mark.unit, pytest.mark.q1]


def test_one_key_per_provider_in_the_os_users_bible_music_service() -> None:
    key = token_hex()
    backend = Mock()
    store = SystemCredentials(lambda: backend)
    backend.get_password.return_value = None
    assert store.read_key("other") is None
    backend.get_password.assert_called_once_with("Bible Music", "other")
    store.save_key("mureka", key)
    backend.set_password.assert_called_once_with("Bible Music", "mureka", key)
    backend.get_password.return_value = key
    assert store.read_key("mureka") == key
    backend.get_password.assert_called_with("Bible Music", "mureka")
    store.remove_key("other")
    backend.delete_password.assert_called_once_with("Bible Music", "other")


@pytest.mark.parametrize("operation", ["read_key", "save_key", "remove_key"])
@pytest.mark.parametrize("installed", [True, False])
def test_backend_failures_cannot_expose_a_key(operation: str, installed: bool) -> None:
    value = token_hex()
    factory = Mock()
    if installed:
        backend = factory.return_value
        for call in (
            backend.get_password,
            backend.set_password,
            backend.delete_password,
        ):
            call.side_effect = RuntimeError(value)
    else:
        factory.side_effect = ImportError(value)
    store = SystemCredentials(factory)
    args = ("mureka", value) if operation == "save_key" else ("mureka",)
    with pytest.raises(CredentialUnavailable) as failure:
        getattr(store, operation)(*args)
    assert failure.value.__context__ is None
    assert value not in "".join(format_exception(failure.value))


@pytest.mark.parametrize("system", ["aix", "freebsd", "zos"])
def test_no_automatic_or_plaintext_fallback(
    system: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr("bible_music.credential_adapter.credentials.platform", system)
    with pytest.raises(CredentialUnavailable):
        system_keyring()


@pytest.mark.parametrize(
    ("system", "module", "name"),
    [
        ("darwin", "macOS", "Keyring"),
        ("linux", "SecretService", "Keyring"),
        ("win32", "Windows", "WinVaultKeyring"),
    ],
)
def test_only_the_native_backend_is_opened(
    system: str, module: str, name: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    import sys
    from types import ModuleType

    monkeypatch.setattr(
        "bible_music.credential_adapter.credentials.platform", system.encode().decode()
    )
    backend = ModuleType(module)
    factory = Mock()
    setattr(backend, name, factory)
    monkeypatch.setitem(sys.modules, f"keyring.backends.{module}", backend)
    assert system_keyring() is factory.return_value
