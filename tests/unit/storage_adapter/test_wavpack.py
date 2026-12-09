import sys
from pathlib import Path

import pytest

from bible_music.storage_adapter.audio_codec import AudioCodecError
from bible_music.storage_adapter.wavpack import WavPackCodec

pytestmark = [pytest.mark.unit, pytest.mark.q1]


@pytest.mark.parametrize(
    "header", [b"FORM\x00\x00\x00\x00WAVE", b"RIFF\x00\x00\x00\x00AVI "]
)
def test_compress_requires_a_wav_container(header: bytes) -> None:
    with pytest.raises(AudioCodecError, match="Expected a WAV container"):
        WavPackCodec().encode(header)


def test_restore_wav_reports_missing_decoder(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setattr(sys, "executable", str(tmp_path / "python"))
    monkeypatch.setenv("PATH", str(tmp_path))

    with pytest.raises(AudioCodecError, match="Could not run wvunpack"):
        WavPackCodec().decode(b"wvpk")
