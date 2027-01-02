import json
from collections.abc import Callable, Iterator
from hashlib import sha256
from io import BytesIO
from pathlib import Path
from wave import open as open_wav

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

pytestmark = [pytest.mark.acceptance, pytest.mark.functional, pytest.mark.q2]

WAV_PATH = (
    Path(__file__).parents[2]
    / "fixtures"
    / "replays"
    / "overlapping-vocals"
    / "take.wav"
)


class RecordedOverlapListener:
    def __init__(self, wav: bytes) -> None:
        self._wav = wav

    def listen(
        self, audio: bytes, neutral_id: str
    ) -> tuple[str, tuple[ObservedWord, ...]]:
        assert audio == self._wav
        assert neutral_id.startswith("clip-")
        return "Recorded overlap listener", (
            ObservedWord("hold", WordTiming(300, 550)),
            ObservedWord("fast", WordTiming(580, 900, TimingPrecision.APPROXIMATE)),
            ObservedWord("to", WordTiming(980, 1150)),
            ObservedWord("hope", WordTiming(1180, 1550)),
        )


@pytest.fixture
def overlapping_wav() -> bytes:
    # The second phrase is a separate example for the manual listener check.
    excerpt = BytesIO()
    with open_wav(str(WAV_PATH), "rb") as full, open_wav(excerpt, "wb") as first_phrase:
        first_phrase.setparams(full.getparams())
        first_phrase.writeframes(full.readframes(full.getframerate() * 2))
    return excerpt.getvalue()


@pytest.fixture
def solo_before_overlap() -> bool:
    return False


@pytest.fixture
def registered_echo(
    review_database: Path, overlapping_wav: bytes, solo_before_overlap: bool
) -> None:
    words = ["hold", "firm" if solo_before_overlap else "fast", "to", "hope"]
    placements = (
        (
            (0, "Verse", "lead", 0, 2, "first_use", None, None),
            (1, "Chorus", "lead", 2, 4, "first_use", None, None),
            (2, "Chorus", "backing", 2, 4, "echo", 1, 1),
        )
        if solo_before_overlap
        else (
            (0, "Verse", "lead", 0, 4, "first_use", None, None),
            (1, "Verse", "backing", 0, 2, "echo", 0, 0),
        )
    )
    with connect(review_database) as connection:
        initialize_schema(connection)
        with write_transaction(connection):
            connection.execute(
                """
                INSERT INTO arrangement_revisions (
                    arrangement_id, revision, plan_id, plan_revision, edition,
                    source_start, source_stop, scripture_words,
                    structure_authority, structure_direction, genre_authority, genre_direction,
                    prompt_authority, prompt_direction, latitude, refrain, structure, genre, prompt
                ) VALUES (
                    'overlapping-vocals', '1', 'hope-plan', '1', 'synthetic-edition-1',
                    0, 4, ?,
                    'DELEGATED', '', 'FIXED', 'Folk', 'DELEGATED', '', 'BALANCED', '',
                    ?, 'Folk', 'Overlap the lead and backing voices.'
                )
                """,
                (json.dumps(words), "TERMINAL" if solo_before_overlap else "VERSE"),
            )
            connection.executemany(
                """
                INSERT INTO arrangement_placements (
                    arrangement_id, arrangement_revision, position, section, voice,
                    source_start, source_stop, origin, echo_of, overlaps_with
                ) VALUES ('overlapping-vocals', '1', ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                placements,
            )
            connection.execute("""
                INSERT INTO registered_takes (take_id, audio_revision, arrangement_id, arrangement_revision)
                VALUES ('overlapping-vocals', 'original', 'overlapping-vocals', '1')
                """)
            connection.execute(
                """
                INSERT INTO take_audio_revisions (take_id, revision, sha256, payload)
                VALUES ('overlapping-vocals', 'original', ?, ?)
                """,
                (
                    sha256(overlapping_wav).hexdigest(),
                    WavPackCodec().encode(overlapping_wav),
                ),
            )


@pytest.fixture
def producer_reviewing_overlapping_vocals(
    review_database: Path,
    registered_echo: None,
    overlapping_wav: bytes,
    qt_wait: Callable[[Callable[[], bool]], bool],
    monkeypatch: pytest.MonkeyPatch,
) -> Iterator[TakeReviewScenario]:
    driver = QtTakeReviewDriver(
        review_database, qt_wait, monkeypatch, RecordedOverlapListener(overlapping_wav)
    )
    try:
        yield driver
    finally:
        driver.close()


def test_producer_reopens_unclear_vocal_attribution_and_auditions_the_same_recording(
    producer_reviewing_overlapping_vocals: TakeReviewScenario,
    overlapping_wav: bytes,
    tmp_path: Path,
) -> None:
    producer = producer_reviewing_overlapping_vocals
    producer.open_take("overlapping-vocals")
    review_id = producer.review_selected_take()
    producer.expect_review_outcome("Inconclusive")
    producer.expect_finding_count(1)
    producer.expect_uncertain_vocal_parts("lead", "backing")
    before_restart = producer.review_evidence()
    assert "Transcript · Inconclusive" in before_restart
    assert "Listen for each part. Which voice carries the words?" in before_restart
    producer.play_audition_window()

    producer.restart()
    producer.open_take("overlapping-vocals")
    producer.open_review_from_history(outcome="Inconclusive", review_id=review_id)
    producer.expect_revisions(
        take_id="overlapping-vocals",
        audio_revision="original",
        arrangement_id="overlapping-vocals",
        arrangement_revision="1",
    )
    producer.expect_uncertain_vocal_parts("lead", "backing")
    assert producer.review_evidence() == before_restart
    producer.play_audition_window()
    destination = tmp_path / "auditioned-overlap.wav"
    producer.export_wav(destination)
    assert destination.read_bytes() == overlapping_wav


@pytest.mark.parametrize("solo_before_overlap", [True])
def test_producer_reopens_a_clear_substitution_and_unclear_vocal_attribution(
    producer_reviewing_overlapping_vocals: TakeReviewScenario,
) -> None:
    producer = producer_reviewing_overlapping_vocals
    producer.open_take("overlapping-vocals")
    review_id = producer.review_selected_take()
    producer.expect_review_outcome("Inconclusive")
    producer.expect_finding_count(2)
    producer.select_lyric_finding(
        1,
        kind="Substituted lyrics",
        expected_lyrics="firm",
        heard_lyrics="fast",
        approximate_window_ms=(580, 900),
    )
    substitution = producer.review_evidence()
    producer.play_audition_window()
    producer.select_finding(2)
    producer.expect_uncertain_vocal_parts("lead", "backing")
    producer.expect_inferred_audition_window(580, 1550)
    attribution = producer.review_evidence()
    producer.play_audition_window()

    producer.restart()
    producer.open_take("overlapping-vocals")
    producer.open_review_from_history(outcome="Inconclusive", review_id=review_id)
    producer.expect_revisions(
        take_id="overlapping-vocals",
        audio_revision="original",
        arrangement_id="overlapping-vocals",
        arrangement_revision="1",
    )
    producer.expect_finding_count(2)
    assert producer.review_evidence() == substitution
    producer.play_audition_window()
    producer.select_finding(2)
    assert producer.review_evidence() == attribution
    producer.play_audition_window()
