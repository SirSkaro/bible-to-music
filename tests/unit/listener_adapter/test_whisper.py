from collections.abc import Iterable, Iterator
from dataclasses import dataclass
from typing import BinaryIO

import pytest

from bible_music.domain.take_review import ObservedWord, TimeSpan, TimingPrecision
from bible_music.listener_adapter.whisper import ListenerUnavailable, WhisperListener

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
        ObservedWord("we", TimeSpan(1230, 2411), TimingPrecision.APPROXIMATE),
        ObservedWord("sing", None, TimingPrecision.APPROXIMATE),
    )


def test_listener_extracts_words_from_the_model_tokens() -> None:
    model = CannedModel()
    model.segments = (
        Segment(
            (
                ModelWord(" Don't!", 0.0, 0.2),
                ModelWord("JESUS!", None, None),
                ModelWord("give—thanks", 0.2, 0.8),
                ModelWord("...", 0.8, 0.9),
            )
        ),
    )

    _, words = WhisperListener(lambda: (model, "canned model")).listen(
        b"wav bytes", "clip-002"
    )

    assert words == (
        ObservedWord("don't", TimeSpan(0, 200), TimingPrecision.APPROXIMATE),
        ObservedWord("jesus", None, TimingPrecision.APPROXIMATE),
        ObservedWord("give", None, TimingPrecision.APPROXIMATE),
        ObservedWord("thanks", None, TimingPrecision.APPROXIMATE),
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
    model = CannedModel()
    model.segments = (Segment((ModelWord("joy", start, end),)),)

    _, words = WhisperListener(lambda: (model, "canned model")).listen(
        b"wav bytes", "clip-002"
    )

    assert words == (ObservedWord("joy", None, TimingPrecision.APPROXIMATE),)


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
