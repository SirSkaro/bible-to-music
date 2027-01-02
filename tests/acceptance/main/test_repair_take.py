from collections.abc import Callable, Iterator
from hashlib import sha256
from io import BytesIO
from pathlib import Path
from wave import open as open_wav

import pytest

from bible_music.domain.take_review import ObservedWord, WordTiming
from bible_music.storage_adapter.sqlite import (
    connect,
    initialize_schema,
    write_transaction,
)
from bible_music.storage_adapter.wavpack import WavPackCodec

from .qt_driver import QtTakeReviewDriver
from .take_review_scenario import TakeReviewScenario

pytestmark = [pytest.mark.acceptance, pytest.mark.functional, pytest.mark.q2]

TAKE_ID = "hold-on"


def _synthetic_wav(amplitude: int) -> bytes:
    # Three seconds of synthetic PCM stand in for each prerecorded full mix.
    cycle = amplitude.to_bytes(2, "little", signed=True) * 20
    cycle += (-amplitude).to_bytes(2, "little", signed=True) * 20
    buffer = BytesIO()
    with open_wav(buffer, "wb") as wav:
        wav.setnchannels(1)
        wav.setsampwidth(2)
        wav.setframerate(16000)
        wav.writeframes(cycle * 1200)
    return buffer.getvalue()


@pytest.fixture
def original_wav() -> bytes:
    return _synthetic_wav(300)


@pytest.fixture
def repaired_wav() -> bytes:
    return _synthetic_wav(500)


class RecordedRepairListener:
    def __init__(self, original_wav: bytes, repaired_wav: bytes) -> None:
        self._original = original_wav
        self._repair = repaired_wav

    def listen(
        self, audio: bytes, neutral_id: str
    ) -> tuple[str, tuple[ObservedWord, ...]]:
        assert neutral_id.startswith("clip-")
        start = (
            ObservedWord("we", WordTiming(100, 250)),
            ObservedWord("sing", WordTiming(420, 650)),
        )
        end = (ObservedWord("joy", WordTiming(900, 1150)),)
        if audio == self._original:
            return "Recorded repair listener", (*start, *end)
        assert audio == self._repair
        return "Recorded repair listener", (
            *start,
            ObservedWord("with", WordTiming(820, 890)),
            *end,
        )


@pytest.fixture
def registered_original(review_database: Path, original_wav: bytes) -> None:
    with connect(review_database) as connection:
        initialize_schema(connection)
        with write_transaction(connection):
            connection.execute("""
                INSERT INTO arrangement_revisions (
                    arrangement_id, revision, plan_id, plan_revision, edition,
                    source_start, source_stop, scripture_words,
                    structure_authority, structure_direction, genre_authority, genre_direction,
                    prompt_authority, prompt_direction, latitude, refrain, structure, genre, prompt
                ) VALUES (
                    'hold-on', '1', 'joy-plan', '1', 'synthetic-edition-1',
                    0, 4, '["we", "sing", "with", "joy"]',
                    'DELEGATED', '', 'FIXED', 'Folk', 'DELEGATED', '', 'BALANCED', '',
                    'VERSE', 'Folk', 'Sing the verse softly.'
                )
                """)
            connection.execute("""
                INSERT INTO arrangement_placements (
                    arrangement_id, arrangement_revision, position, section, voice,
                    source_start, source_stop, origin
                ) VALUES ('hold-on', '1', 0, 'Verse', 'lead', 0, 4, 'first_use')
                """)
            connection.execute("""
                INSERT INTO registered_takes (
                    take_id, audio_revision, arrangement_id, arrangement_revision
                ) VALUES ('hold-on', 'original', 'hold-on', '1')
                """)
            connection.execute(
                """
                INSERT INTO take_audio_revisions (take_id, revision, sha256, payload)
                VALUES ('hold-on', 'original', ?, ?)
                """,
                (sha256(original_wav).hexdigest(), WavPackCodec().encode(original_wav)),
            )


@pytest.fixture
def producer_repairing_a_take(
    review_database: Path,
    registered_original: None,
    original_wav: bytes,
    repaired_wav: bytes,
    qt_wait: Callable[[Callable[[], bool]], bool],
    monkeypatch: pytest.MonkeyPatch,
) -> Iterator[TakeReviewScenario]:
    listener = RecordedRepairListener(original_wav, repaired_wav)
    driver = QtTakeReviewDriver(review_database, qt_wait, monkeypatch, listener)
    try:
        yield driver
    finally:
        driver.close()


def test_producer_repairs_a_take_and_auditions_its_new_audio_revision(
    producer_repairing_a_take: TakeReviewScenario,
    original_wav: bytes,
    repaired_wav: bytes,
    tmp_path: Path,
) -> None:
    producer = producer_repairing_a_take
    producer.open_take(TAKE_ID)
    original_review = producer.review_selected_take()
    producer.expect_single_omission("with", inferred_window_ms=(420, 1150))

    rendered = tmp_path / "rendered.wav"
    rendered.write_bytes(repaired_wav)
    repair = producer.register_repair(rendered, joins_ms=(800, 2200))
    assert repair != "original"
    rendered.unlink()
    producer.expect_parent_audio_revision("original")
    producer.expect_repair_joins(800, 2200)
    producer.play_repair_join(800)
    producer.play_repair_join(2200)
    repaired_review = producer.review_selected_take()
    producer.expect_review_matches_arrangement()
    assert "Listener: Recorded repair listener · full mix" in producer.review_evidence()

    producer.restart()
    producer.open_take(TAKE_ID)
    producer.expect_review_history((original_review,))
    producer.open_review_from_history(
        outcome="Omitted lyrics", review_id=original_review
    )
    producer.expect_revisions(
        take_id=TAKE_ID,
        audio_revision="original",
        arrangement_id=TAKE_ID,
        arrangement_revision="1",
    )
    producer.expect_single_omission("with", inferred_window_ms=(420, 1150))
    assert "Transcript · Differs" in producer.review_evidence()
    producer.play_audition_window()
    original_export = tmp_path / "original-reviewed.wav"
    producer.export_wav(original_export)
    assert original_export.read_bytes() == original_wav

    producer.select_audio_revision(repair)
    producer.expect_parent_audio_revision("original")
    producer.expect_repair_joins(800, 2200)
    producer.play_repair_join(2200)
    producer.expect_review_history((repaired_review,))
    producer.open_review_from_history(
        outcome="Matches arrangement", review_id=repaired_review
    )
    producer.expect_revisions(
        take_id=TAKE_ID,
        audio_revision=repair,
        arrangement_id=TAKE_ID,
        arrangement_revision="1",
    )
    evidence = producer.review_evidence()
    assert "Transcript · Agrees" in evidence
    assert "Transcript · Differs" not in evidence
    assert "Pronunciation · Unassessed" in evidence
    producer.play_take()
    repaired_export = tmp_path / "repair-reviewed.wav"
    producer.export_wav(repaired_export)
    assert repaired_export.read_bytes() == repaired_wav


def test_a_repair_with_an_ambiguous_timeline_leaves_the_original_selected(
    producer_repairing_a_take: TakeReviewScenario,
    tmp_path: Path,
) -> None:
    producer = producer_repairing_a_take
    producer.open_take(TAKE_ID)
    # Three seconds of mono 16-bit silence. The declared four-byte frame halves it.
    wav = bytearray(_synthetic_wav(0))
    wav[32:34] = b"\x04\0"
    rendered = tmp_path / "ambiguous.wav"
    rendered.write_bytes(wav)
    producer.expect_repair_refused(rendered, "frame size")
