"""Perform an approved arrangement in a single speaking voice."""

import subprocess
import wave
from collections.abc import Callable
from pathlib import Path
from tempfile import TemporaryDirectory

from bible_music.app.generation.errors import GenerationFailed, GenerationRejected
from bible_music.domain.arrangement import Arrangement


class SpokenPerformance:
    def __init__(self, speak: Callable[[str], bytes]) -> None:
        self._speak = speak

    def generate(self, approval: Arrangement) -> bytes:
        lines = (
            " ".join(approval.placement_words(index))
            for index in range(len(approval.placements))
        )
        return self._speak("\n".join(lines))


def speak(text: str) -> bytes:
    """Use macOS speech offline. Keep the workspace copy only."""
    try:
        scratch = TemporaryDirectory()
    except OSError as error:
        raise GenerationRejected(
            "Could not create temporary storage for speech."
        ) from error
    with scratch as directory:
        wav = Path(directory, "spoken.wav")
        try:
            subprocess.run(
                [
                    "/usr/bin/say",
                    "-o",
                    str(wav),
                    "--file-format=WAVE",
                    "--data-format=LEI16@22050",
                    "-f",
                    "-",
                ],
                input=text.encode(),
                check=True,
                timeout=120,
            )
        except OSError as error:
            raise GenerationRejected(
                "Offline speech requires macOS with a local voice."
            ) from error
        except subprocess.SubprocessError as error:
            raise GenerationFailed("Local speech synthesis failed.") from error
        try:
            with wave.open(str(wav)) as audio:
                if not audio.getnframes():
                    raise GenerationFailed("The local voice produced no audio.")
            return wav.read_bytes()
        except (OSError, EOFError, wave.Error) as error:
            raise GenerationFailed("Could not read the spoken recording.") from error
