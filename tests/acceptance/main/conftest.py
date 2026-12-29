from collections.abc import Callable, Iterator
from pathlib import Path

import pytest

from bible_music.domain.take_review import (
    ObservedWord,
    TimingPrecision,
    WordTiming,
)
from bible_music.storage_adapter.sqlite import (
    connect,
    initialize_schema,
    write_transaction,
)
from bible_music.storage_adapter.wavpack import WavPackCodec

from .qt_driver import QtTakeReviewDriver
from .take_review_scenario import TakeReviewScenario

FIXTURES = Path(__file__).parents[2] / "fixtures"
REPEATED_WAV = FIXTURES / "replays" / "repeated-chorus" / "take.wav"
TERMINAL_WAV = FIXTURES / "replays" / "terminal-chorus" / "take.wav"

REPEATED_CHORUS_WITH_OMISSION = (
    ObservedWord("we", WordTiming(20, 180, TimingPrecision.APPROXIMATE)),
    ObservedWord("sing", WordTiming(220, 560, TimingPrecision.APPROXIMATE)),
    ObservedWord("joy", WordTiming(790, 1100, TimingPrecision.APPROXIMATE)),
    ObservedWord("give"),
    ObservedWord("thanks"),
    ObservedWord("give"),
    ObservedWord("thanks"),
)


class LocalKeychain:
    def __init__(self) -> None:
        self.keys: dict[tuple[str, str], str] = {}
        self.locked = False
        self.lookups: list[str] = []

    @property
    def reads(self) -> int:
        return len(self.lookups)

    def get_password(self, service: str, username: str) -> str | None:
        self.lookups.append(username)
        if self.locked:
            raise RuntimeError("Locked")
        return self.keys.get((service, username))

    def set_password(self, service: str, username: str, password: str) -> None:
        self.keys[service, username] = password

    def delete_password(self, service: str, username: str) -> None:
        del self.keys[service, username]


@pytest.fixture
def local_keys(monkeypatch: pytest.MonkeyPatch) -> LocalKeychain:
    keys = LocalKeychain()
    monkeypatch.setattr("bible_music.main.desktop.system_keyring", lambda: keys)
    return keys


class RecordedListener:
    def __init__(
        self, repeated_chorus: tuple[ObservedWord, ...] = REPEATED_CHORUS_WITH_OMISSION
    ) -> None:
        self.calls = 0
        self._repeated_chorus = repeated_chorus

    def listen(
        self, audio: bytes, neutral_id: str
    ) -> tuple[str, tuple[ObservedWord, ...]]:
        self.calls += 1
        assert neutral_id.startswith("clip-")
        if audio == TERMINAL_WAV.read_bytes():
            return "Recorded listener", tuple(
                ObservedWord(word) for word in "we sing with joy give thanks".split()
            )
        assert audio == REPEATED_WAV.read_bytes()
        return "Recorded listener", self._repeated_chorus


@pytest.fixture
def review_database(tmp_path: Path) -> Path:
    workspace = tmp_path / "workspace"
    workspace.mkdir()
    return workspace / "reviews.sqlite"


@pytest.fixture
def repeated_chorus_wav() -> bytes:
    return REPEATED_WAV.read_bytes()


@pytest.fixture
def chorus_arrangements(review_database: Path) -> None:
    arrangements = FIXTURES / "registered_chorus_arrangements.sql"
    with connect(review_database) as connection:
        initialize_schema(connection)
        with write_transaction(connection):
            connection.executescript(arrangements.read_text(encoding="utf-8"))


@pytest.fixture
def registered_choruses(review_database: Path, chorus_arrangements: None) -> None:
    codec = WavPackCodec()
    with connect(review_database) as connection:
        with write_transaction(connection):
            connection.execute("""
                INSERT INTO registered_takes (
                    take_id, audio_revision, arrangement_id, arrangement_revision
                ) VALUES ('repeated-chorus', 'original', 'repeated-chorus', '1'),
                         ('terminal-chorus', 'original', 'terminal-chorus', '1')
                """)
            connection.executemany(
                """
                INSERT INTO take_audio_revisions (take_id, revision, sha256, payload)
                VALUES (?, 'original', ?, ?)
                """,
                (
                    (
                        "repeated-chorus",
                        "7e050a083c9b5ba155d2826f084f0886ca7f80cb500fcb84aa2cf5b5fc483fc8",
                        codec.encode(REPEATED_WAV.read_bytes()),
                    ),
                    (
                        "terminal-chorus",
                        "dc45c7612f2ffb970dfee63025dead92c8ca53a24a4e3255d9f8fcab62697fa0",
                        codec.encode(TERMINAL_WAV.read_bytes()),
                    ),
                ),
            )


@pytest.fixture
def registered_take_with_multiple_omissions(
    review_database: Path, registered_choruses: None
) -> None:
    with connect(review_database) as connection, write_transaction(connection):
        connection.execute("""
            INSERT INTO arrangement_revisions (
                arrangement_id, revision, plan_id, plan_revision, edition,
                source_start, source_stop, scripture_words,
                structure_authority, structure_direction, genre_authority, genre_direction,
                prompt_authority, prompt_direction, latitude, refrain, structure, genre, prompt
            ) VALUES (
                'multiple-omissions', '1', 'omissions-plan', '1',
                'synthetic-edition-1', 10, 18,
                '["we", "will", "sing", "with", "great", "joy", "give", "thanks"]',
                'DELEGATED', '', 'FIXED', 'Folk', 'DELEGATED', '', 'BALANCED', '',
                'REPEATED', 'Folk', 'Repeat the chorus in harmony.'
            )
            """)
        connection.execute("""
            INSERT INTO arrangement_placements (
                arrangement_id, arrangement_revision, position, section, voice,
                source_start, source_stop, origin
            ) VALUES
                ('multiple-omissions', '1', 0, 'Verse', 'lead', 10, 16, 'first_use'),
                ('multiple-omissions', '1', 1, 'Chorus', 'lead', 16, 18, 'first_use'),
                ('multiple-omissions', '1', 2, 'Chorus', 'lead', 16, 18, 'repeat')
            """)
        connection.execute("""
            INSERT INTO registered_takes (
                take_id, audio_revision, arrangement_id, arrangement_revision
            ) VALUES ('multiple-omissions', 'original', 'multiple-omissions', '1')
            """)
        connection.execute("""
            INSERT INTO take_audio_revisions (take_id, revision, sha256, payload)
            SELECT 'multiple-omissions', revision, sha256, payload
            FROM take_audio_revisions
            WHERE take_id = 'repeated-chorus' AND revision = 'original'
            """)


@pytest.fixture
def saved_omission(review_database: Path, registered_choruses: None) -> str:
    seed = FIXTURES / "saved_omission.sql"
    with connect(review_database) as connection:
        connection.executescript(seed.read_text(encoding="utf-8"))
    return "review-repeat"


@pytest.fixture
def damaged_audio(review_database: Path, saved_omission: str) -> None:
    with connect(review_database) as connection:
        connection.execute(
            "UPDATE take_audio_revisions SET payload = ? WHERE take_id = ?",
            (b"damaged", "repeated-chorus"),
        )


@pytest.fixture
def producer_with_review_history(
    review_database: Path,
    saved_omission: str,
    qt_wait: Callable[[Callable[[], bool]], bool],
    monkeypatch: pytest.MonkeyPatch,
) -> Iterator[TakeReviewScenario]:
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


@pytest.fixture
def producer_reviewing_wrong_and_extra_lyrics(
    review_database: Path,
    registered_choruses: None,
    qt_wait: Callable[[Callable[[], bool]], bool],
    monkeypatch: pytest.MonkeyPatch,
) -> Iterator[TakeReviewScenario]:
    observation = (
        ObservedWord("we"),
        ObservedWord("sing"),
        ObservedWord("in", WordTiming(570, 760, TimingPrecision.APPROXIMATE)),
        ObservedWord("joy"),
        ObservedWord("give"),
        ObservedWord("thanks"),
        ObservedWord("lift", WordTiming(1500, 1620, TimingPrecision.APPROXIMATE)),
        ObservedWord("your", WordTiming(1630, 1700, TimingPrecision.APPROXIMATE)),
        ObservedWord("voice", WordTiming(1710, 1910, TimingPrecision.APPROXIMATE)),
        ObservedWord("give"),
        ObservedWord("thanks"),
    )
    driver = QtTakeReviewDriver(
        review_database, qt_wait, monkeypatch, RecordedListener(observation)
    )
    try:
        yield driver
    finally:
        driver.close()


@pytest.fixture
def producer_reviewing_ambiguous_lyrics(
    review_database: Path,
    registered_choruses: None,
    qt_wait: Callable[[Callable[[], bool]], bool],
    monkeypatch: pytest.MonkeyPatch,
) -> Iterator[TakeReviewScenario]:
    with connect(review_database) as connection, write_transaction(connection):
        connection.execute("""
            UPDATE arrangement_revisions
            SET source_stop = 18,
                scripture_words = '["we", "sing", "with", "hope", "joy", "joy", "give", "thanks"]'
            WHERE arrangement_id = 'repeated-chorus'
            """)
        connection.execute("""
            UPDATE arrangement_placements
            SET source_start = CASE position WHEN 0 THEN 10 ELSE 16 END,
                source_stop = CASE position WHEN 0 THEN 16 ELSE 18 END
            WHERE arrangement_id = 'repeated-chorus'
            """)

    observation = (
        ObservedWord("we"),
        ObservedWord("sing", WordTiming(220, 560, TimingPrecision.APPROXIMATE)),
        ObservedWord("in", WordTiming(570, 760, TimingPrecision.APPROXIMATE)),
        ObservedWord("hope", WordTiming(790, 900, TimingPrecision.APPROXIMATE)),
        ObservedWord("joy", WordTiming(940, 1100, TimingPrecision.APPROXIMATE)),
        ObservedWord("give", WordTiming(1140, 1440, TimingPrecision.APPROXIMATE)),
        ObservedWord("thanks"),
        ObservedWord("give"),
        ObservedWord("thanks"),
    )
    driver = QtTakeReviewDriver(
        review_database, qt_wait, monkeypatch, RecordedListener(observation)
    )
    try:
        yield driver
    finally:
        driver.close()
