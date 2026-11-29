from collections.abc import Iterator
from sqlite3 import Connection

import pytest

from bible_music.storage_adapter.sqlite import connect


@pytest.fixture
def connection() -> Iterator[Connection]:
    with connect(":memory:") as database:
        yield database
