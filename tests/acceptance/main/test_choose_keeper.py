from collections.abc import Callable, Iterator
from pathlib import Path
from typing import Protocol

import pytest

from bible_music.storage_adapter.sqlite import connect, write_transaction

from .conftest import TERMINAL_WAV
from .qt_driver import QtTakeReviewDriver
from .take_review_scenario import TakeReviewScenario

pytestmark = [pytest.mark.acceptance, pytest.mark.functional, pytest.mark.q2]


class KeeperSelectionScenario(TakeReviewScenario, Protocol):
    def compare_under_rubric(self, name: str, revision: str, criteria: str) -> None: ...

    def judge_selected_revision(
        self, score: int, reason: str, *, checked_joins: bool = False
    ) -> None: ...

    def compare_finalists(self) -> None: ...

    def expect_finalists(self, *expected: tuple[str, str, int]) -> None: ...

    def audition_finalist(self, position: int) -> None: ...

    def choose_finalist_as_keeper(self) -> None: ...

    def expect_keeper(self, take: str, revision: str, score: int) -> None: ...

    def export_keeper(self, destination: Path) -> None: ...


@pytest.fixture
def producer_choosing_a_keeper(
    review_database: Path,
    registered_choruses: None,
    qt_wait: Callable[[Callable[[], bool]], bool],
    monkeypatch: pytest.MonkeyPatch,
) -> Iterator[KeeperSelectionScenario]:
    with connect(review_database) as connection, write_transaction(connection):
        connection.execute("""
            INSERT INTO registered_takes (
                take_id, audio_revision, arrangement_id, arrangement_revision
            ) VALUES ('another-chorus', 'original', 'repeated-chorus', '1')
            """)
        connection.execute("""
            INSERT INTO take_audio_revisions (take_id, revision, sha256, payload)
            SELECT 'another-chorus', revision, sha256, payload
            FROM take_audio_revisions WHERE take_id = 'repeated-chorus'
            """)
    driver = QtTakeReviewDriver(review_database, qt_wait, monkeypatch, None)
    try:
        yield driver
    finally:
        driver.close()


def test_producer_keeps_the_auditioned_revision_after_a_stronger_repair(
    producer_choosing_a_keeper: KeeperSelectionScenario,
    repeated_chorus_wav: bytes,
    tmp_path: Path,
) -> None:
    producer = producer_choosing_a_keeper
    producer.open_take("terminal-chorus")
    producer.compare_under_rubric(
        "Learn the words", "1", "Require every word. Score ease of singing along."
    )
    producer.play_take()
    producer.judge_selected_revision(90, "Clear words and easy to sing.")
    producer.open_take("another-chorus")
    producer.play_take()
    producer.judge_selected_revision(70, "Clear words with a harder melody.")
    producer.open_take("repeated-chorus")
    producer.play_take()
    producer.judge_selected_revision(80, "The chorus is easy to remember.")
    producer.compare_finalists()
    producer.expect_finalists(
        ("terminal-chorus", "original", 90),
        ("repeated-chorus", "original", 80),
        ("another-chorus", "original", 70),
    )
    producer.audition_finalist(2)
    producer.choose_finalist_as_keeper()
    producer.expect_keeper("repeated-chorus", "original", 80)

    repair_file = tmp_path / "stronger-repair.wav"
    repair_file.write_bytes(TERMINAL_WAV.read_bytes())
    repair = producer.register_repair(repair_file, joins_ms=(800,))
    producer.play_repair_join(800)
    producer.play_take()
    producer.judge_selected_revision(
        96, "The phrase is easier to learn.", checked_joins=True
    )
    producer.compare_finalists()
    producer.expect_finalists(
        ("repeated-chorus", repair, 96),
        ("terminal-chorus", "original", 90),
        ("another-chorus", "original", 70),
    )

    producer.restart()
    producer.open_take("repeated-chorus")
    producer.compare_under_rubric(
        "Learn the words", "1", "Require every word. Score ease of singing along."
    )
    producer.expect_keeper("repeated-chorus", "original", 80)
    producer.expect_finalists(
        ("terminal-chorus", "original", 90),
        ("repeated-chorus", "original", 80),
        ("another-chorus", "original", 70),
    )
    producer.compare_finalists()
    producer.expect_finalists(
        ("repeated-chorus", repair, 96),
        ("terminal-chorus", "original", 90),
        ("another-chorus", "original", 70),
    )
    selected_wav = tmp_path / "keeper.wav"
    producer.export_keeper(selected_wav)
    assert selected_wav.read_bytes() == repeated_chorus_wav
