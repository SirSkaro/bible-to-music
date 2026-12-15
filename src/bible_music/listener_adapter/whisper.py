"""Translate a local Whisper transcription into full-mix word evidence."""

import re
from collections.abc import Callable, Iterable, Iterator
from io import BytesIO
from math import isfinite
from typing import BinaryIO, Protocol

from bible_music.domain.take_review import (
    ObservedWord,
    TimingPrecision,
    WordTiming,
    normalize_lyric_spelling,
)

_WORD = re.compile(r"[^\W_]+(?:['-][^\W_]+)*")


class TranscriptionWord(Protocol):
    @property
    def word(self) -> str: ...

    @property
    def start(self) -> float | None: ...

    @property
    def end(self) -> float | None: ...


class TranscriptionSegment(Protocol):
    @property
    def words(self) -> Iterable[TranscriptionWord] | None: ...


class WhisperModel(Protocol):
    """The portion of faster-whisper's API used by this adapter."""

    def transcribe(
        self,
        audio: BinaryIO,
        *,
        word_timestamps: bool,
        vad_filter: bool,
        condition_on_previous_text: bool,
    ) -> tuple[Iterable[TranscriptionSegment], object]: ...


class ListenerUnavailable(ValueError):
    """A live listen could not supply trustworthy evidence."""


class WhisperListener:
    def __init__(self, load_model: Callable[[], tuple[WhisperModel, str]]) -> None:
        self._load_model = load_model

    def listen(
        self, audio: bytes, neutral_id: str
    ) -> tuple[str, tuple[ObservedWord, ...]]:
        try:
            model, provenance = self._load_model()
            with BytesIO(audio) as wav:
                segments, _ = model.transcribe(
                    wav,
                    word_timestamps=True,
                    vad_filter=False,
                    condition_on_previous_text=False,
                )
                words = tuple(_observed_words(segments))
        except ListenerUnavailable:
            raise
        except Exception as error:
            raise ListenerUnavailable(
                f"Whisper could not listen to {neutral_id}. {error}"
            ) from error
        return provenance, words


def _observed_words(segments: Iterable[TranscriptionSegment]) -> Iterator[ObservedWord]:
    for segment in segments:
        if segment.words is None:
            raise ListenerUnavailable(
                "Whisper returned a segment without word evidence."
            )
        for word in segment.words:
            text = normalize_lyric_spelling(word.word)
            tokens = _WORD.findall(text)
            timing = _timing(word.start, word.end) if len(tokens) == 1 else None
            for token in tokens:
                yield ObservedWord(token, timing)


def _timing(start: float | None, end: float | None) -> WordTiming | None:
    if (
        start is None
        or end is None
        or not (isfinite(start) and isfinite(end))
        or start < 0
    ):
        return None
    start_ms, end_ms = round(start * 1000), round(end * 1000)
    return (
        WordTiming(start_ms, end_ms, TimingPrecision.APPROXIMATE)
        if start_ms < end_ms
        else None
    )
