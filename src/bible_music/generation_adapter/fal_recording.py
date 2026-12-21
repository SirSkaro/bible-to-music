"""One fal result may describe the same performance in several formats."""

import wave
from dataclasses import dataclass, field
from io import BytesIO
from re import fullmatch
from typing import Self

from bible_music.app.generation.errors import RecoveryFailed


def _song(reply: dict[str, object]) -> dict[str, object]:
    match reply.get("songs", [{}]):
        case [dict() as copy]:
            for name in ("audio", "wav_audio", "song_id"):
                if name in copy and name in reply and reply[name] != copy[name]:
                    raise RecoveryFailed("Conflicting fal song result.")
            return reply | copy
    raise RecoveryFailed("Expected exactly one fal song result.")


@dataclass(frozen=True)
class Original:
    result_id: str
    _file: object = field(repr=False)

    @classmethod
    def from_result(cls, job: str, reply: dict[str, object]) -> Self:
        song = _song(reply)
        identity = song.get("song_id")
        if identity is None:
            identity = f"request:{job}"
        elif (
            not isinstance(identity, str)
            or not identity.strip()
            or identity.startswith("request:")
        ):
            raise RecoveryFailed("Invalid fal result identity.")
        audio = song.get("audio")
        if not isinstance(audio, dict):
            raise RecoveryFailed("Missing fal result audio.")
        wav = song.get("wav_audio")
        return cls(identity, audio if wav is None else wav)

    def download_url(self) -> str:
        match self._file:
            case {"url": str(url)} as file if file.get("content_type") in (
                None,
                "audio/wav",
                "audio/x-wav",
            ):
                if fullmatch(
                    r"https://v3b[.]fal[.]media/files/(?:[a-zA-Z0-9_-][a-zA-Z0-9_.-]*/)*[a-zA-Z0-9_-][a-zA-Z0-9_.-]*",
                    url,
                ):
                    return url
        raise RecoveryFailed("No trusted fal WAV link.")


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
    raise RecoveryFailed("fal media is not a complete PCM WAV.")
