"""Publish an exported recording at the producer's chosen path."""

from pathlib import Path
from tempfile import TemporaryDirectory


class LocalWavExporter:
    def __init__(self, database: Path) -> None:
        database = database.resolve()
        self._workspace_files = tuple(
            database.with_name(database.name + suffix)
            for suffix in ("", "-journal", "-wal", "-shm")
        )

    def export_wav(self, audio: bytes, destination: str) -> None:
        target = Path(destination)
        try:
            if self._is_workspace_file(target.resolve()):
                raise ValueError(
                    "Choose a destination outside the workspace database files."
                )
            directory = target.parent.resolve()
            with TemporaryDirectory(dir=directory) as temporary:
                staged = Path(temporary) / "audio.wav"
                staged.write_bytes(audio)
                staged.replace(directory / target.name)
        except OSError as error:
            raise ValueError(
                f"Could not export the WAV to {destination!r}: {error.strerror}"
            ) from error

    def _is_workspace_file(self, target: Path) -> bool:
        return target in self._workspace_files or (
            target.exists()
            and any(
                workspace_file.exists() and target.samefile(workspace_file)
                for workspace_file in self._workspace_files
            )
        )
