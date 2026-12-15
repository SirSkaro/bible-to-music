from collections.abc import Iterable, Iterator
from dataclasses import dataclass
from typing import BinaryIO

import pytest

from bible_music.domain.arrangement import Arrangement, LyricPlacement
from bible_music.domain.scripture import (
    PassagePlanRevision,
    ScriptureRange,
    SongPassage,
)
from bible_music.domain.take_review import (
    ObservedWord,
    ReviewOutcome,
    TimingPrecision,
    WordTiming,
    assess_lyrics,
)
from bible_music.listener_adapter.whisper import ListenerUnavailable, WhisperListener
from tests.fixtures.treatments import VERSE_ONLY

pytestmark = [pytest.mark.unit, pytest.mark.q1]


@dataclass(frozen=True)
class ModelWord:
    word: str
    start: float | None
    end: float | None


@dataclass(frozen=True)
class Segment:
    words: tuple[ModelWord, ...] | None


class CannedModel:
    segments: Iterable[Segment] = (
        Segment((ModelWord(" We,", 1.23, 2.411), ModelWord(" sing", None, None))),
    )

    def transcribe(
        self,
        audio: BinaryIO,
        *,
        word_timestamps: bool,
        vad_filter: bool,
        condition_on_previous_text: bool,
    ) -> tuple[Iterable[Segment], object]:
        assert audio.read() == b"wav bytes"
        assert word_timestamps and not vad_filter and not condition_on_previous_text
        return iter(self.segments), None


def test_listener_reports_ordered_words_with_approximate_or_unavailable_timing() -> (
    None
):
    listener = WhisperListener(lambda: (CannedModel(), "canned model"))

    provenance, words = listener.listen(b"wav bytes", "clip-001")

    assert provenance == "canned model"
    assert words == (
        ObservedWord("we", WordTiming(1230, 2411, TimingPrecision.APPROXIMATE)),
        ObservedWord("sing"),
    )


def listen_to(*tokens: ModelWord) -> tuple[ObservedWord, ...]:
    model = CannedModel()
    model.segments = (Segment(tokens),)
    listener = WhisperListener(lambda: (model, "canned model"))
    _, words = listener.listen(b"wav bytes", "clip-002")
    return words


@pytest.mark.parametrize(
    ("arranged", "transcribed", "spelling"),
    [
        pytest.param("İsa", "İsa", "i\u0307sa", id="case-fold-adds-dot"),
        pytest.param("İsa", "i\u0307sa", "i\u0307sa", id="dot-in-transcript"),
        pytest.param("Don’t", " Don't!", "don't", id="straight-apostrophe"),
        pytest.param("Don't", "“Don’t”", "don't", id="curly-apostrophe"),
        pytest.param("well-known", "WELL-KNOWN.", "well-known", id="hyphen-minus"),
        pytest.param("café", "cafe\u0301", "café", id="decomposed-accent"),
    ],
)
def test_one_arranged_word_matches_with_its_own_approximate_timing(
    arranged: str, transcribed: str, spelling: str
) -> None:
    verse = ScriptureRange("edition", 5, 6)
    arrangement = Arrangement.create(
        "1",
        SongPassage(PassagePlanRevision("plan", "1"), verse),
        (arranged,),
        (LyricPlacement("Verse", "lead", verse),),
        VERSE_ONLY,
    )

    words = listen_to(ModelWord(transcribed, 1.0, 2.0))

    assert words == (
        ObservedWord(spelling, WordTiming(1000, 2000, TimingPrecision.APPROXIMATE)),
    )
    assert assess_lyrics(arrangement.expected_words(), words) == (
        ReviewOutcome.MATCH,
        (),
    )


@pytest.mark.parametrize("transcribed", ["give—thanks", "give thanks"])
def test_one_interval_covering_two_words_cannot_time_either_word(
    transcribed: str,
) -> None:
    words = listen_to(
        ModelWord("We", 0.0, 0.2),
        ModelWord(transcribed, 0.2, 0.8),
        ModelWord("...", 0.8, 0.9),
        ModelWord("JESUS!", None, None),
    )

    assert words == (
        ObservedWord("we", WordTiming(0, 200, TimingPrecision.APPROXIMATE)),
        ObservedWord("give"),
        ObservedWord("thanks"),
        ObservedWord("jesus"),
    )


@pytest.mark.parametrize(
    ("start", "end"),
    [
        pytest.param(0.9, None, id="missing-end"),
        pytest.param(float("nan"), 1.2, id="nonfinite-start"),
        pytest.param(1.2, float("inf"), id="nonfinite-end"),
        pytest.param(-0.0001, 0.1, id="negative-start"),
        pytest.param(1.3, 1.3, id="zero-duration"),
        pytest.param(1.5, 1.4, id="reversed"),
    ],
)
def test_listener_preserves_a_word_when_its_timing_is_unusable(
    start: float, end: float | None
) -> None:
    words = listen_to(ModelWord("joy", start, end))

    assert words == (ObservedWord("joy"),)


def test_listener_reports_missing_word_evidence() -> None:
    model = CannedModel()
    model.segments = (Segment(None),)

    with pytest.raises(
        ListenerUnavailable,
        match=r"^Whisper returned a segment without word evidence\.$",
    ):
        WhisperListener(lambda: (model, "canned model")).listen(
            b"wav bytes", "clip-003"
        )


def test_listener_reports_a_model_failure_during_transcription() -> None:
    def interrupted() -> Iterator[Segment]:
        yield Segment((ModelWord("we", 0.0, 0.2),))
        raise RuntimeError("decoding interrupted")

    model = CannedModel()
    model.segments = interrupted()

    with pytest.raises(
        ListenerUnavailable,
        match=r"Whisper could not listen to clip-004.*decoding interrupted",
    ):
        WhisperListener(lambda: (model, "canned model")).listen(
            b"wav bytes", "clip-004"
        )
