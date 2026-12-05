"""Load the optional local checkpoint only for an explicitly requested listen."""

from importlib import import_module
from importlib.metadata import version
from pathlib import Path

from .whisper import ListenerUnavailable, WhisperModel

MODEL_DIRECTORY = Path(".models/whisper-large-v2")
CHECKPOINT = "Systran/faster-whisper-large-v2@f0fe81560cb8b68660e564f55dd99207059c092e"
_MODEL_FILES = ("config.json", "tokenizer.json", "vocabulary.txt", "model.bin")


def load_whisper(model_directory: Path) -> tuple[WhisperModel, str]:
    if not all((model_directory / name).is_file() for name in _MODEL_FILES):
        raise ListenerUnavailable(
            f"The Whisper checkpoint is missing or incomplete in {model_directory}. "
            "See the live listening setup in the README."
        )
    try:
        whisper = import_module("faster_whisper")
    except ImportError as error:
        raise ListenerUnavailable(
            "The optional faster-whisper runtime could not be loaded. "
            "See the live listening setup in the README."
        ) from error
    model: WhisperModel = whisper.WhisperModel(
        str(model_directory),
        device="cpu",
        compute_type="int8",
        cpu_threads=4,
        local_files_only=True,
    )
    provenance = (
        f"{CHECKPOINT} · faster-whisper {version('faster-whisper')}, "
        f"CTranslate2 {version('ctranslate2')} · CPU INT8, 4 threads, "
        "word timestamps, no VAD, no previous-text conditioning"
    )
    return model, provenance
