import sqlite3
from collections.abc import Callable
from contextlib import closing
from importlib.resources import files
from pathlib import Path

import pytest

from .qt_driver import QtTakeReviewDriver
from .take_review_scenario import TakeReviewScenario


@pytest.fixture
def review_database(tmp_path: Path) -> Path:
    return tmp_path / "reviews.sqlite"


@pytest.fixture
def saved_omission(review_database: Path) -> str:
    schema = files("bible_music.storage_adapter").joinpath(
        "migrations", "0001_create_take_reviews.sql"
    )
    seed = Path(__file__).parent / "fixtures" / "saved_omission_v1.sql"
    with closing(sqlite3.connect(review_database)) as connection:
        connection.execute("PRAGMA foreign_keys = ON")
        connection.executescript(schema.read_text(encoding="utf-8"))
        connection.executescript(seed.read_text(encoding="utf-8"))
    return "review-repeat"


@pytest.fixture
def producer(
    review_database: Path, qt_wait: Callable[[Callable[[], bool]], bool]
) -> TakeReviewScenario:
    return QtTakeReviewDriver(review_database, qt_wait)
