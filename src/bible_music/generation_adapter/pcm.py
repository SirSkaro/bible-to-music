"""Verify the generated original without re-encoding it."""

import wave
from collections.abc import Iterator
from io import SEEK_CUR, BytesIO
from struct import Struct
from struct import error as StructError

from bible_music.app.generation.errors import RecoveryFailed

_RIFF = Struct("<4sI4s")
_CHUNK = Struct("<4sI")
_FORMAT = Struct("<HHIIHH")
_EXTENSION = Struct("<HHI16s")


def require_wav(raw: bytes) -> None:
    if not is_complete_pcm(raw):
        raise RecoveryFailed("Downloaded media is not a complete PCM WAV.")


def is_complete_pcm(raw: bytes) -> bool:
    try:
        return _has_complete_frames(_chunks(raw))
    except StructError:
        return False


def _has_complete_frames(chunks: Iterator[tuple[bytes, memoryview]]) -> bool:
    frame_size = None
    found_audio = False
    for name, payload in chunks:
        if name == b"fmt ":
            if frame_size is not None:
                return False
            frame_size = _pcm_frame_size(payload)
        elif name == b"data":
            if (
                found_audio
                or not frame_size
                or not payload
                or len(payload) % frame_size
            ):
                return False
            found_audio = True
    return found_audio


def _chunks(raw: bytes) -> Iterator[tuple[bytes, memoryview]]:
    stream = BytesIO(raw)
    container, size, form = _RIFF.unpack(stream.read(_RIFF.size))
    if container != b"RIFF" or form != b"WAVE" or size + 8 != len(raw):
        raise StructError
    view = memoryview(raw)
    while stream.tell() < len(raw):
        name, size = _CHUNK.unpack(stream.read(_CHUNK.size))
        start = stream.tell()
        end = stream.seek(size, SEEK_CUR)
        if size % 2:
            stream.seek(1, SEEK_CUR)  # The RIFF pad is outside the payload.
        if stream.tell() > len(raw):
            raise StructError
        yield name, view[start:end]


def _pcm_frame_size(payload: memoryview) -> int:
    kind, channels, rate, byte_rate, alignment, bits = _FORMAT.unpack_from(payload)
    if kind == wave.WAVE_FORMAT_EXTENSIBLE:
        size, _, _, subtype = _EXTENSION.unpack_from(payload, _FORMAT.size)
        if not 22 <= size <= len(payload) - _FORMAT.size - 2:
            raise StructError
        if subtype != wave.KSDATAFORMAT_SUBTYPE_PCM:
            raise StructError
    elif kind != wave.WAVE_FORMAT_PCM:
        raise StructError
    if not rate or byte_rate != rate * alignment:
        raise StructError
    if alignment != channels * ((bits + 7) // 8):
        raise StructError
    return alignment
