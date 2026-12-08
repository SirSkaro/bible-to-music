import sqlite3
from collections.abc import Callable, Iterator
from contextlib import closing
from importlib.resources import files
from pathlib import Path
from shutil import copyfile

import pytest

from bible_music.domain.take_review import ObservedWord, TimeSpan, TimingPrecision
from bible_music.storage_adapter.sqlite import connect, initialize_schema

from .qt_driver import QtTakeReviewDriver
from .take_review_scenario import TakeReviewScenario

FIXTURES = Path(__file__).parents[2] / "fixtures"
REPEATED_WAV = FIXTURES / "replays" / "repeated-chorus" / "take.wav"
TERMINAL_WAV = FIXTURES / "replays" / "terminal-chorus" / "take.wav"


class RecordedListener:
    def listen(
        self, audio: bytes, neutral_id: str
    ) -> tuple[str, tuple[ObservedWord, ...]]:
        assert neutral_id.startswith("clip-")
        if audio == TERMINAL_WAV.read_bytes():
            return "Recorded listener", tuple(
                ObservedWord(word) for word in "we sing with joy give thanks".split()
            )
        assert audio == REPEATED_WAV.read_bytes()
        return "Recorded listener", (
            ObservedWord("we"),
            ObservedWord("sing", TimeSpan(220, 560), TimingPrecision.APPROXIMATE),
            ObservedWord("joy", TimeSpan(790, 1100), TimingPrecision.APPROXIMATE),
            ObservedWord("give"),
            ObservedWord("thanks"),
            ObservedWord("give"),
            ObservedWord("thanks"),
        )


@pytest.fixture
def relocated_wav(tmp_path: Path) -> Path:
    target = tmp_path / "relocated.wav"
    copyfile(REPEATED_WAV, target)
    return target


@pytest.fixture
def review_database(tmp_path: Path) -> Path:
    workspace = tmp_path / "workspace"
    workspace.mkdir()
    return workspace / "reviews.sqlite"


@pytest.fixture
def managed_wav(review_database: Path) -> None:
    audio = review_database.parent / "audio"
    audio.mkdir()
    copyfile(
        REPEATED_WAV,
        audio / "7e050a083c9b5ba155d2826f084f0886ca7f80cb500fcb84aa2cf5b5fc483fc8.wav",
    )


@pytest.fixture
def repeated_chorus_wav() -> bytes:
    return REPEATED_WAV.read_bytes()


@pytest.fixture
def registered_choruses(review_database: Path) -> None:
    arrangements = FIXTURES / "registered_chorus_arrangements.sql"
    with connect(review_database) as connection:
        initialize_schema(connection)
        connection.executescript(arrangements.read_text(encoding="utf-8"))
        connection.executemany(
            """
            INSERT INTO registered_takes (
                take_id, audio_revision, arrangement_id, arrangement_revision, wav_location
            ) VALUES (?, ?, ?, '1', ?)
            """,
            (
                (
                    "repeated-chorus",
                    "7e050a083c9b5ba155d2826f084f0886ca7f80cb500fcb84aa2cf5b5fc483fc8",
                    "repeated-chorus",
                    str(REPEATED_WAV),
                ),
                (
                    "terminal-chorus",
                    "dc45c7612f2ffb970dfee63025dead92c8ca53a24a4e3255d9f8fcab62697fa0",
                    "terminal-chorus",
                    str(TERMINAL_WAV),
                ),
            ),
        )


@pytest.fixture
def saved_omission(review_database: Path) -> str:
    schema = files("bible_music.storage_adapter").joinpath(
        "migrations", "0001_create_take_reviews.sql"
    )
    seed = FIXTURES / "saved_omission_v1.sql"
    with closing(sqlite3.connect(review_database)) as connection:
        connection.execute("PRAGMA foreign_keys = ON")
        connection.executescript(schema.read_text(encoding="utf-8"))
        connection.executescript(seed.read_text(encoding="utf-8"))
        connection.execute("PRAGMA user_version = 1")
    return "review-repeat"


@pytest.fixture
def producer_with_review_history(
    review_database: Path,
    registered_choruses: None,
    managed_wav: None,
    qt_wait: Callable[[Callable[[], bool]], bool],
    monkeypatch: pytest.MonkeyPatch,
) -> Iterator[TakeReviewScenario]:
    seed = FIXTURES / "saved_omission_v1.sql"
    with connect(review_database) as connection:
        connection.executescript(seed.read_text(encoding="utf-8"))
        connection.execute(
            "UPDATE registered_takes SET wav_location = ? WHERE take_id = ?",
            (str(review_database.parent / "unavailable.wav"), "repeated-chorus"),
        )
    driver = QtTakeReviewDriver(review_database, qt_wait, monkeypatch, None)
    try:
        yield driver
    finally:
        driver.close()


@pytest.fixture
def producer(
    review_database: Path,
    qt_wait: Callable[[Callable[[], bool]], bool],
    monkeypatch: pytest.MonkeyPatch,
) -> Iterator[TakeReviewScenario]:
    driver = QtTakeReviewDriver(
        review_database, qt_wait, monkeypatch, RecordedListener()
    )
    try:
        yield driver
    finally:
        driver.close()
