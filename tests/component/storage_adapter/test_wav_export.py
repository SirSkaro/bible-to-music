from pathlib import Path

import pytest

from bible_music.storage_adapter.wav_export import LocalWavExporter

pytestmark = [pytest.mark.component, pytest.mark.q1]


def test_export_replaces_the_chosen_copy_with_the_exact_wav(tmp_path: Path) -> None:
    database = tmp_path / "workspace.sqlite"
    database.write_bytes(b"workspace data")
    destination = tmp_path / "export.wav"
    destination.write_bytes(b"older export")
    wav = b"the exact audio"

    LocalWavExporter(database).export_wav(wav, str(destination))

    assert destination.read_bytes() == wav


@pytest.mark.parametrize("suffix", ["", "-journal", "-wal", "-shm"])
def test_export_never_overwrites_the_open_workspace(
    tmp_path: Path, suffix: str
) -> None:
    database = tmp_path / "workspace.sqlite"
    destination = database.with_name(database.name + suffix)
    destination.write_bytes(b"workspace data")

    with pytest.raises(ValueError, match="workspace database"):
        LocalWavExporter(database).export_wav(b"export", str(destination))

    assert destination.read_bytes() == b"workspace data"


def test_export_reports_a_destination_that_cannot_be_written(tmp_path: Path) -> None:
    destination = tmp_path / "missing" / "export.wav"

    with pytest.raises(ValueError, match="Could not export the WAV"):
        LocalWavExporter(tmp_path / "workspace.sqlite").export_wav(
            b"audio", str(destination)
        )


def test_export_preserves_a_destination_that_aliases_the_workspace(
    tmp_path: Path,
) -> None:
    database = tmp_path / "workspace.sqlite"
    database.write_bytes(b"workspace data")
    alias = tmp_path / "alias.wav"
    alias.hardlink_to(database)

    with pytest.raises(ValueError, match="workspace database"):
        LocalWavExporter(database).export_wav(b"export", str(alias))

    assert alias.read_bytes() == database.read_bytes() == b"workspace data"
