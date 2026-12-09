"""Compress and restore complete WAV containers with WavPack."""

import os
import subprocess
import sys
from pathlib import Path


class WavPackError(RuntimeError):
    """The codec could not encode or restore the recording."""


def compress_wav(wav: bytes) -> bytes:
    if not (wav.startswith((b"RIFF", b"RF64")) and wav.startswith(b"WAVE", 8)):
        raise WavPackError("Expected a WAV container.")
    return _run("wavpack", ("-hhx",), wav)


def restore_wav(payload: bytes) -> bytes:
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
        raise WavPackError(f"Could not run {program}: {error}") from error
    except subprocess.CalledProcessError as error:
        detail = error.stderr.decode(errors="replace").strip()
        raise WavPackError(f"{program} failed: {detail}") from error
    return result.stdout
