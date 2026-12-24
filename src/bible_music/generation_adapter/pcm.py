"""Verify the downloaded original without re-encoding it."""

import wave
from io import BytesIO

from bible_music.app.generation.errors import RecoveryFailed


def require_wav(raw: bytes) -> None:
    try:
        if int.from_bytes(raw[4:8], "little") + 8 == len(raw):
            with wave.open(BytesIO(raw)) as audio:
                frames = audio.getnframes()
                if frames:
                    audio.setpos(frames - 1)
                    if (
                        len(audio.readframes(1))
                        == audio.getsampwidth() * audio.getnchannels()
                    ):
                        return
    except (EOFError, RuntimeError, wave.Error):
        pass
    raise RecoveryFailed("Downloaded media is not a complete PCM WAV.")
