"""Compress and restore complete WAV containers with WavPack."""

import os
import subprocess
import sys
from pathlib import Path

from .audio_codec import AudioCodecError


class WavPackCodec:
    """Store complete WAV files with the lossless WavPack CLI."""

    def encode(self, wav: bytes) -> bytes:
        if not (wav.startswith((b"RIFF", b"RF64")) and wav.startswith(b"WAVE", 8)):
            raise AudioCodecError("Expected a WAV container.")
        return _run("wavpack", ("-hhx",), wav)

    def decode(self, payload: bytes) -> bytes:
        return _run("wvunpack", (), payload)


def _run(program: str, options: tuple[str, ...], data: bytes) -> bytes:
    bin_dir = str(Path(sys.executable).parent)
    path = os.pathsep.join((bin_dir, *os.get_exec_path()))
    try:
        result = subprocess.run(
            [program, "-q", *options, "-", "-o", "-"],
            input=data,
            capture_output=True,
            check=True,
            env={**os.environ, "PATH": path},
        )
    except OSError as error:
        raise AudioCodecError(f"Could not run {program}: {error}") from error
    except subprocess.CalledProcessError as error:
        detail = error.stderr.decode(errors="replace").strip()
        raise AudioCodecError(f"{program} failed: {detail}") from error
    return result.stdout
