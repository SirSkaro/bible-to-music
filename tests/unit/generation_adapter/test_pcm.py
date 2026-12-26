import wave
from io import BytesIO
from pathlib import Path
from struct import pack

import pytest

from bible_music.app.generation.errors import RecoveryFailed
from bible_music.generation_adapter.pcm import require_wav

pytestmark = [pytest.mark.unit, pytest.mark.q1]


def test_a_truncated_data_chunk_in_an_otherwise_valid_wav_is_not_an_original() -> None:
    raw = (
        Path(__file__).parents[2] / "fixtures/replays/repeated-chorus/take.wav"
    ).read_bytes()
    truncated = raw[:4] + (len(raw) - 1008).to_bytes(4, "little") + raw[8:-1000]
    with pytest.raises(RecoveryFailed, match="media"):
        require_wav(truncated)


def pcm(frames: int, channels: int, width: int) -> bytes:
    raw = BytesIO()
    with wave.open(raw, "wb") as file:
        file.setparams((channels, width, 44100, 0, "NONE", ""))
        file.writeframes(bytes(frames * channels * width))
    return raw.getvalue()


@pytest.mark.parametrize(
    ("channels", "width"), [(1, 1), (1, 2), (2, 2), (2, 3), (2, 4)]
)
def test_pcm_sample_sizes_and_channel_counts(channels: int, width: int) -> None:
    require_wav(pcm(2, channels, width))


def test_a_full_song_can_exceed_the_json_limit_and_use_all_four_size_bytes() -> None:
    require_wav(pcm(4_200_000, 2, 2))


def test_unaccounted_bytes_after_the_container_are_not_part_of_the_original() -> None:
    with pytest.raises(RecoveryFailed, match="media"):
        require_wav(pcm(1, 2, 2) + b"not audio")


@pytest.mark.parametrize("missing_bytes", [1, 2, 3, 4])
def test_a_partial_last_frame_cannot_supply_a_complete_stereo_mix(
    missing_bytes: int,
) -> None:
    raw = pcm(3, 2, 2)
    short = (
        raw[:4]
        + (len(raw) - 8 - missing_bytes).to_bytes(4, "little")
        + raw[8:-missing_bytes]
    )
    with pytest.raises(RecoveryFailed, match="media"):
        require_wav(short)


@pytest.mark.parametrize(
    "raw",
    [
        b"RIFF\x04\0\0\0WAVE",
        b"RIFF\0\0\0\0",
        b"RIFF\x01\0\0\0X",
    ],
)
def test_empty_or_malformed_containers_are_not_auditionable(raw: bytes) -> None:
    with pytest.raises(RecoveryFailed, match="media"):
        require_wav(raw)


@pytest.mark.parametrize("difference", [-1, 1])
def test_mismatched_container_lengths_are_not_accepted(difference: int) -> None:
    raw = (
        Path(__file__).parents[2] / "fixtures/replays/repeated-chorus/take.wav"
    ).read_bytes()
    resized = raw[:4] + (len(raw) - 8 + difference).to_bytes(4, "little") + raw[8:]
    with pytest.raises(RecoveryFailed, match="media"):
        require_wav(resized)


def test_riff_padding_cannot_complete_a_sample_frame() -> None:
    raw = pcm(2, 1, 2)
    padded = raw[:40] + (3).to_bytes(4, "little") + raw[44:]
    with pytest.raises(RecoveryFailed, match="media"):
        require_wav(padded)


@pytest.mark.parametrize(
    ("offset", "field"),
    [
        pytest.param(20, b"\x00\0", id="unknown-encoding"),
        pytest.param(20, b"\x03\0", id="float"),
        pytest.param(24, bytes(8), id="zero-rate"),
        pytest.param(28, bytes(4), id="inconsistent-byte-rate"),
        pytest.param(28, pack("<I", 352800), id="double-byte-rate"),
        pytest.param(28, pack("<IH", 88200, 2), id="mono-alignment-in-stereo"),
        pytest.param(28, pack("<IH", 352800, 8), id="double-frame-alignment"),
    ],
)
def test_incoherent_pcm_layout_is_not_a_recording(offset: int, field: bytes) -> None:
    raw = bytearray(pcm(2, 2, 2))
    raw[offset : offset + len(field)] = field
    with pytest.raises(RecoveryFailed, match="media"):
        require_wav(bytes(raw))


def chunk(tag: bytes, payload: bytes) -> bytes:
    return pack("<4sI", tag, len(payload)) + payload + bytes(len(payload) % 2)


def riff(*chunks: bytes) -> bytes:
    return chunk(b"RIFF", b"WAVE" + b"".join(chunks))


def test_odd_sized_metadata_and_complete_odd_sized_audio_can_coexist() -> None:
    require_wav(
        riff(
            chunk(b"JUNK", b"fmt "),
            pcm(1, 1, 1)[12:36],
            chunk(b"iXML", b"data!"),
            chunk(b"data", b"abc"),
            chunk(b"LIST", b"INFO"),
        )
    )


@pytest.mark.parametrize(
    "trailer",
    [
        pytest.param(b"LIST", id="short-header"),
        pytest.param(b"JUNK\x03\0\0\0abc", id="missing-pad"),
        pytest.param(chunk(b"data", b"ab"), id="second-recording"),
        pytest.param(pcm(1, 2, 2)[12:36], id="changed-format"),
    ],
)
def test_an_incomplete_or_ambiguous_wrapper_after_the_audio_is_recoverable(
    trailer: bytes,
) -> None:
    with pytest.raises(RecoveryFailed, match="media"):
        require_wav(riff(pcm(2, 1, 2)[12:], trailer))


def extensible_pcm(
    extension_size: int = 22, subtype: int = 1, extra: bytes = b"", tag: int = 0xFFFE
) -> bytes:
    layout = pack("<HHIIHH", tag, 2, 48000, 384000, 8, 32)
    extension = pack("<HHII", extension_size, 24, 3, subtype) + bytes.fromhex(
        "00001000800000aa00389b71"
    )
    return riff(chunk(b"fmt ", layout + extension + extra), chunk(b"data", bytes(8)))


def test_extensible_pcm_uses_the_container_width_for_frame_alignment() -> None:
    require_wav(extensible_pcm())
    require_wav(extensible_pcm(24, extra=b"ab"))


@pytest.mark.parametrize(
    "raw",
    [
        pytest.param(extensible_pcm(21), id="incomplete-extension"),
        pytest.param(extensible_pcm(23), id="overstated-extension"),
        pytest.param(extensible_pcm(subtype=0), id="unknown-subtype"),
        pytest.param(extensible_pcm(tag=0xFFFF), id="unknown-format-tag"),
        pytest.param(extensible_pcm(subtype=3), id="extensible-float"),
        pytest.param(pcm(0, 1, 2), id="empty-audio"),
        pytest.param(
            riff(extensible_pcm(subtype=3)[12:60], pcm(2, 1, 2)[12:]),
            id="conflicting-format-before-data",
        ),
        pytest.param(riff(chunk(b"data", bytes(8))), id="missing-format"),
        pytest.param(
            riff(chunk(b"fmt ", b""), chunk(b"data", bytes(8))), id="short-format"
        ),
    ],
)
def test_a_recording_needs_a_complete_pcm_format_and_audio(raw: bytes) -> None:
    with pytest.raises(RecoveryFailed, match="media"):
        require_wav(raw)


@pytest.mark.parametrize(
    ("container", "form"),
    [(b"RF64", b"WAVE"), (b"RIFX", b"WAVE"), (b"RIFF", b"AVI "), (b"RIFF", b"WEBP")],
)
def test_pcm_chunks_alone_cannot_establish_a_wave_container(
    container: bytes, form: bytes
) -> None:
    with pytest.raises(RecoveryFailed, match="media"):
        require_wav(chunk(container, form + pcm(1, 1, 2)[12:]))


def test_a_sample_one_bit_wider_than_a_byte_needs_two_bytes() -> None:
    layout = pack("<HHIIHH", 1, 1, 8000, 16000, 2, 9)
    require_wav(riff(chunk(b"fmt ", layout), chunk(b"data", bytes(2))))
