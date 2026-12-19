from contextlib import nullcontext
from sqlite3 import Connection

import pytest

from bible_music.domain.generation_request import GeneratorIdentity
from bible_music.storage_adapter.preferences import SqlitePreferences
from bible_music.storage_adapter.sqlite import initialize_schema

pytestmark = [pytest.mark.component, pytest.mark.q1]


def test_preference_is_optional_and_replaceable(connection: Connection) -> None:
    initialize_schema(connection)
    store = SqlitePreferences(lambda: nullcontext(connection))
    assert store.preferred_generator() is None
    for generator in (
        GeneratorIdentity("mureka", "song", "mureka-o2"),
        GeneratorIdentity("apple", "macOS speech"),
    ):
        store.save_preference(generator)
        assert (
            SqlitePreferences(lambda: nullcontext(connection)).preferred_generator()
            == generator
        )
        assert not connection.in_transaction


def test_a_missing_settings_table_does_not_default_to_speech(
    connection: Connection,
) -> None:
    from bible_music.app.settings.errors import PreferenceError

    store = SqlitePreferences(lambda: nullcontext(connection))
    with pytest.raises(PreferenceError, match="read"):
        store.preferred_generator()
    with pytest.raises(PreferenceError, match="save"):
        store.save_preference(GeneratorIdentity("service", "song"))
    assert not connection.in_transaction
