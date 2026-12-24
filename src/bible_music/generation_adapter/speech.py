"""Perform an approved arrangement in a single speaking voice."""

import subprocess
import wave
from collections.abc import Callable
from pathlib import Path
from tempfile import TemporaryDirectory

from bible_music.app.generation.errors import (
    GenerationFailed,
    GenerationRejected,
    RecordingUnavailable,
    RecoveryFailed,
)
from bible_music.domain.arrangement import Arrangement
from bible_music.domain.generation_progress import GenerationProgress, GenerationReport
from bible_music.domain.generation_request import (
    GeneratedPerformance,
    GenerationRequest,
    GeneratorIdentity,
)
from bible_music.domain.production_run import Evidence, Status
from bible_music.domain.usd import ZERO_USD

_GENERATOR = GeneratorIdentity("apple", "macOS speech")
_FILE_FORMAT = "WAVE"
_DATA_FORMAT = "LEI16@22050"


def _free_performance() -> Evidence:
    return Evidence(Status.SETTLED, charge=ZERO_USD)


class SpokenPerformance:
    def __init__(self, speak: Callable[[str], bytes]) -> None:
        self._speak = speak

    def identity(self) -> GeneratorIdentity:
        return _GENERATOR

    def prepare(self, approval: Arrangement) -> GenerationRequest:
        lines = (
            " ".join(approval.placement_words(index))
            for index in range(len(approval.placements))
        )
        return GenerationRequest(
            approval.revision,
            _GENERATOR,
            "\n".join(lines),
            None,
            f"System default voice · sequential lines · {_FILE_FORMAT} · {_DATA_FORMAT}",
        )

    def performance_count(self) -> int:
        return 1

    def submit(
        self, run_id: str, operation_id: str, request: GenerationRequest
    ) -> tuple[GenerationReport, tuple[GeneratedPerformance, ...]]:
        spoken = GeneratedPerformance("speech", self._speak(request.lyrics))
        return GenerationReport(_free_performance(), (spoken.result_id,)), (spoken,)

    def reconcile(self, progress: GenerationProgress) -> GenerationReport:
        _require_speech(progress)
        raise RecoveryFailed(
            "Local speech has no job history to confirm acceptance. The hold remains."
        )

    def retrieve(self, progress: GenerationProgress, result_id: str) -> bytes:
        _require_speech(progress)
        raise RecordingUnavailable(
            "The temporary speech recording is no longer available."
        )


def _require_speech(progress: GenerationProgress) -> None:
    if progress.request.generator != _GENERATOR:
        raise RecoveryFailed("Reopen with the original generator.")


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
                    f"--file-format={_FILE_FORMAT}",
                    f"--data-format={_DATA_FORMAT}",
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
            raise GenerationFailed(
                "Local speech synthesis failed.", _free_performance()
            ) from error
        try:
            with wave.open(str(wav)) as audio:
                if not audio.getnframes():
                    raise GenerationFailed(
                        "The local voice produced no audio.", _free_performance()
                    )
            return wav.read_bytes()
        except (OSError, EOFError, wave.Error) as error:
            raise GenerationFailed(
                "Could not read the spoken recording.", _free_performance()
            ) from error
