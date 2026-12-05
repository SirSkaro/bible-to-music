from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from bible_music.listener_adapter import runtime
from bible_music.listener_adapter.runtime import load_whisper
from bible_music.listener_adapter.whisper import ListenerUnavailable

pytestmark = [pytest.mark.unit, pytest.mark.q1]


@pytest.fixture
def checkpoint(tmp_path: Path) -> Path:
    for filename in ("config.json", "tokenizer.json", "vocabulary.txt", "model.bin"):
        (tmp_path / filename).touch()
    return tmp_path


def test_checkpoint_is_required_before_importing_the_sdk(
    checkpoint: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    (checkpoint / "tokenizer.json").unlink()
    import_sdk = Mock()
    monkeypatch.setattr(runtime, "import_module", import_sdk)

    with pytest.raises(
        ListenerUnavailable, match="checkpoint is missing or incomplete"
    ):
        load_whisper(checkpoint)

    import_sdk.assert_not_called()


def test_missing_optional_runtime_is_reported(
    checkpoint: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(runtime, "import_module", Mock(side_effect=ImportError))

    with pytest.raises(
        ListenerUnavailable, match="optional faster-whisper runtime could not be loaded"
    ):
        load_whisper(checkpoint)


def test_local_runtime_uses_cpu_int8_and_reports_checkpoint_and_runtime_versions(
    checkpoint: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    constructor = Mock()
    import_sdk = Mock(return_value=SimpleNamespace(WhisperModel=constructor))
    monkeypatch.setattr(runtime, "import_module", import_sdk)
    monkeypatch.setattr(
        runtime,
        "version",
        {"faster-whisper": "1.2.1", "ctranslate2": "4.9.2"}.__getitem__,
    )

    model, provenance = load_whisper(checkpoint)

    import_sdk.assert_called_once_with("faster_whisper")
    constructor.assert_called_once_with(
        str(checkpoint),
        device="cpu",
        compute_type="int8",
        cpu_threads=4,
        local_files_only=True,
    )
    assert model is constructor.return_value
    assert provenance == (
        "Systran/faster-whisper-large-v2@f0fe81560cb8b68660e564f55dd99207059c092e"
        " · faster-whisper 1.2.1, CTranslate2 4.9.2 · CPU INT8, 4 threads, "
        "word timestamps, no VAD, no previous-text conditioning"
    )
