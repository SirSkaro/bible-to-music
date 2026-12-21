import wave
from io import BytesIO
from pathlib import Path

import pytest

from bible_music.app.generation.errors import RecoveryFailed
from bible_music.generation_adapter.fal_recording import Original, require_wav
from tests.fixtures.fal_http import WAV_FILE, WAV_URL

pytestmark = [pytest.mark.unit, pytest.mark.q1]


@pytest.mark.parametrize(
    "change",
    [
        {"songs": []},
        {"songs": [{}, {}]},
        {"songs": None},
        {"songs": ["invalid"]},
        {"song_id": " "},
        {"song_id": 123},
        {"song_id": "request:job-1"},
        {"song_id": "first", "songs": [{"song_id": "second"}]},
        {"songs": [{"audio": {"url": "another"}}]},
        {"audio": None},
    ],
)
def test_one_job_must_identify_one_performance(change: dict[str, object]) -> None:
    with pytest.raises(RecoveryFailed, match="result"):
        Original.from_result("job-1", {"audio": WAV_FILE} | change)


def test_the_nested_copy_can_identify_the_one_performance() -> None:
    recording = Original.from_result(
        "job-1", {"audio": WAV_FILE, "songs": [{"song_id": "one", "audio": WAV_FILE}]}
    )
    assert recording.result_id == "one"
    assert recording.download_url() == WAV_URL
    assert WAV_URL not in repr(recording)


@pytest.mark.parametrize(
    "audio",
    [
        {"content_type": "audio/mpeg", "url": WAV_URL},
        {"url": "http://v3b.fal.media/files/b/key.wav"},
        {"url": "https://v3b.fal.media.evil.test/files/b/key.wav"},
        {"url": "https://v3b.fal.media@else.test/files/b/key.wav"},
        {"url": "https://else.test@v3b.fal.media/files/b/key.wav"},
        {"url": "https://v3b.fal.media:444/files/b/key.wav"},
        {"url": "https://v3b.fal.media/files/../admin"},
        {"url": "https://v3b.fal.media/files/b/key.wav?token=secret"},
        {"url": "https://v3b.fal.media/files/b/key.wav\r\nHeader:private"},
        {"url": 42},
        {},
    ],
)
def test_an_unusable_link_preserves_identity_without_minting_a_token(
    audio: object,
) -> None:
    original = Original.from_result("job-1", {"song_id": "take", "audio": audio})
    assert original.result_id == "take"
    with pytest.raises(RecoveryFailed, match="WAV"):
        original.download_url()


@pytest.mark.parametrize("wav", [42, "url", [], {}])
def test_invalid_companion_metadata_never_falls_back_to_an_mp3(wav: object) -> None:
    original = Original.from_result(
        "job-1",
        {"audio": {"content_type": "audio/mpeg", "url": WAV_URL}, "wav_audio": wav},
    )
    with pytest.raises(RecoveryFailed, match="WAV"):
        original.download_url()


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
