from secrets import token_hex
from unittest.mock import Mock

import pytest

from bible_music.app.settings.commands import (
    RemoveKeyCommand,
    SaveKeyCommand,
    SupplyKeyCommand,
)
from bible_music.app.settings.credentials import (
    InspectKey,
    RemoveKey,
    SaveKey,
    SupplyKey,
)
from bible_music.app.settings.queries import InspectKeyQuery
from bible_music.app.settings.views import KeyStatusView

pytestmark = [pytest.mark.unit, pytest.mark.q2]


def test_only_the_bound_consumer_can_receive_a_key_and_reads_it_afresh() -> None:
    store, receive = Mock(), Mock()
    inspect = InspectKey(store, "mureka")
    supply = SupplyKey(store, "mureka", receive)
    store.read_key.return_value = None
    assert inspect(InspectKeyQuery()) == KeyStatusView(False)
    assert supply(SupplyKeyCommand()) == KeyStatusView(False)
    receive.assert_not_called()
    for _ in range(2):
        value = token_hex()
        command = SaveKeyCommand(value)
        assert value not in repr(command)
        saved = SaveKey(store, "mureka")(command)
        assert saved == KeyStatusView(True)
        store.save_key.assert_called_with("mureka", value)
        store.read_key.return_value = value
        assert inspect(InspectKeyQuery()) == saved
        assert supply(SupplyKeyCommand()) == saved
        receive.assert_called_once_with(value)
        receive.reset_mock()
        store.read_key.assert_called_with("mureka")
        assert value not in repr(saved)
    assert RemoveKey(store, "mureka")(RemoveKeyCommand()) == KeyStatusView(False)
    store.remove_key.assert_called_once_with("mureka")


@pytest.mark.parametrize("invalid", ["", "   ", "before\x00after", "one\ntwo"])
def test_invalid_input_cannot_erase_or_truncate_a_key(invalid: str) -> None:
    store = Mock()
    with pytest.raises(ValueError, match="key"):
        SaveKey(store, "mureka")(SaveKeyCommand(invalid))
    store.save_key.assert_not_called()


def test_credential_failures_reach_the_caller_without_becoming_missing_keys() -> None:
    from bible_music.app.settings.errors import CredentialUnavailable

    store, receive = Mock(), Mock()
    store.read_key.side_effect = CredentialUnavailable
    with pytest.raises(CredentialUnavailable):
        InspectKey(store, "provider")(InspectKeyQuery())
    with pytest.raises(CredentialUnavailable):
        SupplyKey(store, "provider", receive)(SupplyKeyCommand())
    receive.assert_not_called()


def test_a_failing_authentication_client_cannot_expose_a_key() -> None:
    from bible_music.app.settings.errors import CredentialUnavailable

    store, receive = Mock(), Mock()
    value = token_hex()
    store.read_key.return_value = value
    receive.side_effect = ValueError(value)
    with pytest.raises(CredentialUnavailable) as error:
        SupplyKey(store, "provider", receive)(SupplyKeyCommand())
    assert value not in str(error.value)
    assert error.value.__context__ is None
