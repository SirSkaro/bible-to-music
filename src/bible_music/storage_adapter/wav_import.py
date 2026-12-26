"""Read a local full-mix WAV without changing the producer's bytes."""

from io import SEEK_CUR, BytesIO
from pathlib import Path
from struct import Struct
from struct import error as StructError

_RIFF_HEADER = Struct("<4sI4s")
_CHUNK_HEADER = Struct("<4sI")
_RF64_SIZES = Struct("<QQQI")
_WAVE_FORMAT = Struct("<HHIIHH")
_FORMAT_EXTENSION = Struct("<HHIH")
_RF64_DATA_SIZE = 0xFFFFFFFF


class LocalRepairWavReader:
    def read(self, source: str) -> tuple[bytes, int]:
        try:
            wav = Path(source).read_bytes()
        except OSError as error:
            raise ValueError(
                f"Could not read the repaired WAV at {source!r}: {error.strerror}"
            ) from error
        try:
            return wav, _duration_ms(wav)
        except (ValueError, StructError) as error:
            raise ValueError(f"Invalid repaired WAV at {source!r}: {error}") from error


def _duration_ms(wav: bytes) -> int:
    container, size, form = _RIFF_HEADER.unpack_from(wav)
    if form != b"WAVE" or container not in (b"RIFF", b"RF64"):
        raise ValueError("expected a RIFF or RF64 WAVE container")
    offset, rf64_data_size = _RIFF_HEADER.size, None
    if container == b"RF64":
        offset, size, rf64_data_size = _rf64_sizes(wav)
    end = size + 8
    if end > len(wav):
        raise ValueError("the WAV container is truncated")

    stream = BytesIO(wav)
    stream.seek(offset)
    sample_layout = None
    while end - stream.tell() >= _CHUNK_HEADER.size:
        name, size = _CHUNK_HEADER.unpack(stream.read(_CHUNK_HEADER.size))
        if name == b"data" and size == _RF64_DATA_SIZE and rf64_data_size is not None:
            size = rf64_data_size
        if size > end - stream.tell():
            raise ValueError("a WAV chunk extends beyond the container")
        if name == b"data":
            return _audio_duration_ms(sample_layout, size)
        if name == b"fmt ":
            sample_layout = _sample_layout(memoryview(wav)[stream.tell() :][:size])
        stream.seek(size + size % 2, SEEK_CUR)
    raise ValueError("the WAV contains no data chunk")


def _rf64_sizes(wav: bytes) -> tuple[int, int, int]:
    label, size = _CHUNK_HEADER.unpack_from(wav, _RIFF_HEADER.size)
    if label != b"ds64" or size < _RF64_SIZES.size:
        raise ValueError("the RF64 WAV needs a ds64 size chunk")
    start = _RIFF_HEADER.size + _CHUNK_HEADER.size
    riff_size, data_size, _, table_size = _RF64_SIZES.unpack_from(wav, start)
    if size != _RF64_SIZES.size + table_size * 12:
        raise ValueError("the RF64 ds64 size table is malformed")
    return start + size, riff_size, data_size


def _sample_layout(format_chunk: memoryview) -> tuple[int, int]:
    kind, channels, sample_rate, byte_rate, frame_size, bits = _WAVE_FORMAT.unpack_from(
        format_chunk
    )
    if kind == 0xFFFE:
        extension_size, _, _, kind = _FORMAT_EXTENSION.unpack_from(
            format_chunk, _WAVE_FORMAT.size
        )
        if not 22 <= extension_size <= len(format_chunk) - _WAVE_FORMAT.size - 2:
            raise ValueError("the WAVE extensible format chunk is malformed")
    if kind not in (1, 3) or not sample_rate or not frame_size:
        raise ValueError("expected uncompressed PCM or IEEE float audio")
    if (
        frame_size != channels * ((bits + 7) // 8)
        or byte_rate != sample_rate * frame_size
    ):
        raise ValueError("the WAV frame size, channels and rates disagree")
    return sample_rate, frame_size


def _audio_duration_ms(sample_layout: tuple[int, int] | None, size: int) -> int:
    if sample_layout is None:
        raise ValueError("the WAV has no format chunk before its audio data")
    sample_rate, frame_size = sample_layout
    frames, remainder = divmod(size, frame_size)
    if not frames or remainder:
        raise ValueError("the WAV needs complete audio sample frames")
    return frames * 1000 // sample_rate
