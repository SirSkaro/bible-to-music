import json
import sqlite3
from collections.abc import Callable, Iterator
from contextlib import closing
from importlib.resources import files
from pathlib import Path
from shutil import copyfile

import pytest

from bible_music.domain.take_review import ObservedWord, TimeSpan, TimingPrecision

from .qt_driver import QtTakeReviewDriver
from .take_review_scenario import TakeReviewScenario

FIXTURES = Path(__file__).parents[2] / "fixtures"
REPLAYS = FIXTURES / "replays"


class RecordedListener:
    def listen(
        self, audio: bytes, neutral_id: str
    ) -> tuple[str, tuple[ObservedWord, ...]]:
        assert audio == (REPLAYS / "repeated-chorus" / "take.wav").read_bytes()
        assert neutral_id.startswith("clip-")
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
def omission_replay() -> Path:
    return REPLAYS / "repeated-chorus" / "replay.json"


@pytest.fixture
def terminal_chorus_replay() -> Path:
    return REPLAYS / "terminal-chorus" / "replay.json"


@pytest.fixture
def replay_with_edited_lyrics(omission_replay: Path, tmp_path: Path) -> Path:
    replay = json.loads(omission_replay.read_text(encoding="utf-8"))
    replay["arrangement"]["words"][1] = "shout"
    copyfile(omission_replay.with_name("take.wav"), tmp_path / "take.wav")
    manifest = tmp_path / "edited-replay.json"
    manifest.write_text(json.dumps(replay), encoding="utf-8")
    return manifest


@pytest.fixture
def relocated_wav(omission_replay: Path, tmp_path: Path) -> Path:
    target = tmp_path / "relocated.wav"
    copyfile(omission_replay.with_name("take.wav"), target)
    return target


@pytest.fixture
def review_database(tmp_path: Path) -> Path:
    return tmp_path / "reviews.sqlite"


@pytest.fixture
def live_take(omission_replay: Path, tmp_path: Path) -> Path:
    replay = json.loads(omission_replay.read_text(encoding="utf-8"))
    copyfile(omission_replay.with_name("take.wav"), tmp_path / "take.wav")
    manifest = tmp_path / "take.json"
    manifest.write_text(
        json.dumps(
            {
                "format": "bible-music-live-take-v1",
                "audio": replay["audio"],
                "arrangement": replay["arrangement"],
            }
        ),
        encoding="utf-8",
    )
    return manifest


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
