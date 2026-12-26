from pathlib import Path
from struct import pack

import pytest

from bible_music.storage_adapter.wav_import import LocalRepairWavReader

pytestmark = [pytest.mark.unit, pytest.mark.q1]


def _chunk(label: bytes, payload: bytes) -> bytes:
    return label + pack("<I", len(payload)) + payload + b"\0" * (len(payload) % 2)


def _riff(*chunks: bytes) -> bytes:
    body = b"WAVE" + b"".join(chunks)
    return b"RIFF" + pack("<I", len(body)) + body


def _pcm() -> bytes:
    return _chunk(b"fmt ", pack("<HHIIHH", 1, 2, 8000, 32000, 4, 16))


def _rf64(
    *,
    declared_table_size: int = 0,
    size_tag: bytes = b"ds64",
    table_entries: bytes = b"",
    data_size: int = 0xFFFFFFFF,
    extended_data_size: int = 32000,
    before_data: bytes = b"",
) -> bytes:
    audio = bytes(32000)
    chunks = _pcm() + before_data + b"data" + pack("<I", data_size) + audio
    riff_size = len(b"WAVE") + 8 + 28 + len(table_entries) + len(chunks)
    sizes = _chunk(
        size_tag,
        pack("<QQQI", riff_size, extended_data_size, 8000, declared_table_size)
        + table_entries,
    )
    return b"RF64" + pack("<I", 0xFFFFFFFF) + b"WAVE" + sizes + chunks


def _float_format(
    *, tag: int = 3, extension_size: int = 22, extra: bytes = b""
) -> bytes:
    format_body = pack("<HHIIHH", tag, 1, 16000, 64000, 4, 32)
    if tag != 3:
        subtype = bytes.fromhex("0300000000001000800000aa00389b71")
        format_body += pack("<HHI", extension_size, 32, 4) + subtype + extra
    return _chunk(b"fmt ", format_body)


def test_repair_reader_preserves_wav_bytes_and_calculates_duration(
    tmp_path: Path,
) -> None:
    path = tmp_path / "render.wav"
    wav = (
        _riff(
            _chunk(b"JUNK", b"odd"),
            _pcm(),
            _chunk(b"junk", b"tag"),
            _chunk(b"data", bytes(34000)),
        )
        + b"trailing wrapper bytes"
    )
    path.write_bytes(wav)

    assert LocalRepairWavReader().read(str(path)) == (wav, 1062)


@pytest.mark.parametrize(
    "wav",
    [
        _riff(_float_format(), _chunk(b"data", bytes(64000))),
        _riff(_float_format(tag=0xFFFE), _chunk(b"data", bytes(64000))),
        _riff(
            _float_format(tag=0xFFFE, extension_size=24, extra=b"data"),
            _chunk(b"data", bytes(64000)),
        ),
        _rf64(),
        _rf64(declared_table_size=20, table_entries=pack("<4sQ", b"JUNK", 3) * 20),
        _rf64(data_size=32000, extended_data_size=32500),
    ],
    ids=[
        "float",
        "extensible-float",
        "additional-format-data",
        "rf64",
        "rf64-table",
        "rf64-inline-data-size",
    ],
)
def test_repair_reader_measures_wav_formats_used_for_mixing(
    tmp_path: Path, wav: bytes
) -> None:
    path = tmp_path / "render.wav"
    path.write_bytes(wav)

    assert LocalRepairWavReader().read(str(path)) == (wav, 1000)


@pytest.mark.parametrize(
    ("wav", "reason"),
    [
        (b"RIFF", "unpack_from"),
        (b"RIFF" + pack("<I", 4) + b"AVI ", "expected a RIFF or RF64"),
        (b"RIFF" + pack("<I", 4) + b"WRNG", "expected a RIFF or RF64"),
        (b"RIFX" + pack("<I", 4) + b"WAVE", "expected a RIFF or RF64"),
        (_riff(_pcm(), _chunk(b"data", bytes(8)))[:-2], "container is truncated"),
        (_riff(_pcm(), b"data" + pack("<I", 44) + bytes(4)), "extends beyond"),
        (_riff(_pcm()), "contains no data chunk"),
        (_riff(_pcm(), _chunk(b"JUNK", b"x"), b"LIST"), "contains no data chunk"),
        (_riff(_chunk(b"data", bytes(8))), "has no format chunk"),
        (_riff(_chunk(b"fmt ", bytes(12)), _chunk(b"data", bytes(8))), "unpack_from"),
        (_riff(_pcm(), _chunk(b"data", b"")), "complete audio sample frames"),
        (_riff(_pcm(), _chunk(b"data", bytes(5))), "complete audio sample frames"),
        (_rf64(size_tag=b"JUNK"), "needs a ds64 size chunk"),
        (_rf64(declared_table_size=1), "size table is malformed"),
        (_rf64(table_entries=pack("<4sQ", b"JUNK", 3)), "size table is malformed"),
        (_rf64()[:16] + pack("<I", 24) + _rf64()[20:], "needs a ds64 size chunk"),
        (
            _rf64(before_data=b"JUNK" + pack("<I", 0xFFFFFFFF) + bytes(32000)),
            "extends beyond",
        ),
        (
            _rf64(before_data=b"zzzz" + pack("<I", 0xFFFFFFFF) + bytes(32000)),
            "extends beyond",
        ),
        (
            _riff(_float_format(tag=0xFFFE, extension_size=21)),
            "extensible format chunk is malformed",
        ),
        (
            _riff(_float_format(tag=0xFFFE, extension_size=23)),
            "extensible format chunk is malformed",
        ),
        (
            _riff(_float_format(tag=0xFFFF)),
            "expected uncompressed PCM or IEEE float audio",
        ),
        (
            _riff(_chunk(b"fmt ", pack("<HHIIHH", 6, 1, 8000, 8000, 1, 8))),
            "expected uncompressed PCM or IEEE float audio",
        ),
        (
            _riff(_chunk(b"fmt ", pack("<HHIIHH", 1, 1, 0, 0, 1, 8))),
            "expected uncompressed PCM or IEEE float audio",
        ),
        (
            _riff(_chunk(b"fmt ", pack("<HHIIHH", 1, 1, 8000, 0, 0, 8))),
            "expected uncompressed PCM or IEEE float audio",
        ),
    ],
    ids=[
        "short-header",
        "wrong-form",
        "wrong-later-form",
        "wrong-container",
        "truncated",
        "data-length",
        "no-data",
        "partial-chunk-header",
        "no-format",
        "partial-format",
        "no-frames",
        "partial-frame",
        "rf64-missing-sizes",
        "rf64-table-length",
        "rf64-unannounced-table",
        "short-rf64-sizes",
        "rf64-unexpected-junk-marker",
        "rf64-unexpected-metadata-marker",
        "short-extension",
        "oversized-extension",
        "wrong-extension-tag",
        "compressed",
        "zero-sample-rate",
        "zero-frame-size",
    ],
)
def test_repair_reader_rejects_malformed_or_unsupported_wavs(
    tmp_path: Path, wav: bytes, reason: str
) -> None:
    path = tmp_path / "broken.wav"
    path.write_bytes(wav)

    with pytest.raises(ValueError, match=reason):
        LocalRepairWavReader().read(str(path))


def test_repair_reader_explains_an_unreadable_file(tmp_path: Path) -> None:
    path = tmp_path / "missing.wav"

    with pytest.raises(ValueError, match="Could not read the repaired WAV"):
        LocalRepairWavReader().read(str(path))


@pytest.mark.parametrize(
    ("alignment", "byte_rate"),
    [
        pytest.param(2, 16000, id="half-frame"),
        pytest.param(8, 64000, id="double-frame"),
        pytest.param(4, 16000, id="half-byte-rate"),
        pytest.param(4, 64000, id="double-byte-rate"),
    ],
)
def test_the_repair_timeline_requires_a_consistent_stereo_frame_size(
    tmp_path: Path, alignment: int, byte_rate: int
) -> None:
    layout = pack("<HHIIHH", 1, 2, 8000, byte_rate, alignment, 16)
    path = tmp_path / "mix.wav"
    path.write_bytes(_riff(_chunk(b"fmt ", layout), _chunk(b"data", bytes(32000))))
    with pytest.raises(ValueError, match="frame size"):
        LocalRepairWavReader().read(str(path))


def test_a_repair_with_partial_byte_samples_uses_whole_bytes_per_channel(
    tmp_path: Path,
) -> None:
    layout = pack("<HHIIHH", 1, 2, 8000, 32000, 4, 9)
    wav = _riff(_chunk(b"fmt ", layout), _chunk(b"data", bytes(32000)))
    path = tmp_path / "mix.wav"
    path.write_bytes(wav)
    assert LocalRepairWavReader().read(str(path)) == (wav, 1000)
