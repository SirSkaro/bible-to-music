from collections.abc import Callable
from contextlib import AbstractContextManager
from sqlite3 import Connection, Error
from typing import Optional

from bible_music.app.settings.errors import PreferenceError
from bible_music.domain.generation_request import GeneratorIdentity

from .sqlite import write_transaction


class SqlitePreferences:
    def __init__(
        self, connect: Callable[[], AbstractContextManager[Connection]]
    ) -> None:
        self._connect = connect

    def preferred_generator(self) -> Optional[GeneratorIdentity]:
        try:
            with self._connect() as connection:
                return read_preference(connection)
        except Error as error:
            raise PreferenceError("Cannot read this workspace’s generator.") from error

    def save_preference(self, generator: GeneratorIdentity) -> None:
        try:
            with self._connect() as connection, write_transaction(connection):
                connection.execute(
                    "INSERT OR REPLACE INTO workspace_generator (singleton, provider, generator, model) VALUES (1, ?, ?, ?)",
                    (generator.provider, generator.engine, generator.model),
                )
        except Error as error:
            raise PreferenceError("Cannot save this workspace’s generator.") from error


def read_preference(connection: Connection) -> Optional[GeneratorIdentity]:
    row = connection.execute(
        "SELECT provider, generator, model FROM workspace_generator"
    ).fetchone()
    return GeneratorIdentity(*row) if row else None
