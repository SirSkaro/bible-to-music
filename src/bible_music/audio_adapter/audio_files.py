"""Store, verify and export WAV files for exact audio revisions."""

from collections.abc import Callable, Iterator
from contextlib import contextmanager
from hashlib import file_digest, sha256
from hmac import compare_digest
from os import link
from pathlib import Path
from re import fullmatch
from tempfile import TemporaryDirectory
from typing import Optional

from bible_music.domain.take import AudioRevisionRef


class LocalAudioFiles:
    """Resolve and verify workspace, session and registered WAV locations."""

    def __init__(
        self,
        registered_location: Optional[
            Callable[[AudioRevisionRef], Optional[str]]
        ] = None,
        workspace: Optional[Path] = None,
    ) -> None:
        self._locations: dict[AudioRevisionRef, dict[Path, None]] = {}
        self._registered_location = registered_location
        self._workspace_audio = (
            None if workspace is None else workspace.resolve() / "audio"
        )

    def find(self, revision: AudioRevisionRef) -> Optional[Path]:
        for candidate in self._candidates(revision):
            if wav_matches(candidate, revision.revision):
                return candidate
        return None

    def read_audio(self, audio_revision: AudioRevisionRef) -> bytes:
        for candidate in self._candidates(audio_revision):
            try:
                audio = read_verified_wav(candidate, audio_revision.revision)
            except OSError:
                continue
            if audio is not None:
                return audio
        raise ValueError("WAV unavailable for this audio revision.")

    def store_wav(self, audio: bytes) -> str:
        """Store WAV bytes in the workspace and return their revision digest."""
        revision = sha256(audio).hexdigest()
        destination = self._managed_path(revision)
        if destination is None:
            raise ValueError("A workspace is required to store a WAV.")
        destination.parent.mkdir(exist_ok=True)
        with _staged_wav(audio, destination.parent) as staged:
            try:
                link(staged, destination)
            except FileExistsError as error:
                if not wav_matches(destination, revision):
                    raise ValueError(
                        "The workspace WAV conflicts with this revision."
                    ) from error
        return revision

    def export_wav(self, revision: AudioRevisionRef, destination: str) -> None:
        audio = self.read_audio(revision)
        target = Path(destination)
        managed = self._workspace_audio
        try:
            directory = target.parent.resolve()
            if managed is not None and directory.is_relative_to(managed.resolve()):
                raise ValueError(
                    "Choose a destination outside the workspace audio folder."
                )
            with _staged_wav(audio, directory) as staged:
                staged.replace(directory / target.name)
        except OSError as error:
            raise ValueError(
                f"Could not export the WAV to {destination!r}: {error.strerror}"
            ) from error

    def attach(self, revision: AudioRevisionRef, path: Path) -> None:
        location = path.resolve()
        if not wav_matches(location, revision.revision):
            raise ValueError(
                "The selected WAV is unavailable or does not match this audio revision."
            )
        locations = self._locations.setdefault(revision, {})
        locations.pop(location, None)
        locations[location] = None

    def _candidates(self, revision: AudioRevisionRef) -> Iterator[Path]:
        yield from reversed(self._locations.get(revision, {}))
        managed = self._managed_path(revision.revision)
        if managed is not None:
            yield managed
        lookup = self._registered_location
        if lookup is not None:
            location = lookup(revision)
            if location is not None:
                yield Path(location)

    def _managed_path(self, revision: str) -> Optional[Path]:
        if (
            self._workspace_audio is None
            or fullmatch(r"[0-9a-f]{64}", revision) is None
        ):
            return None
        return self._workspace_audio / f"{revision}.wav"


@contextmanager
def _staged_wav(audio: bytes, directory: Path) -> Iterator[Path]:
    with TemporaryDirectory(dir=directory) as staging:
        staged = Path(staging) / "audio.wav"
        staged.write_bytes(audio)
        yield staged


def wav_matches(path: Path, revision: str) -> bool:
    try:
        with path.open("rb") as wav:
            digest = file_digest(wav, "sha256").hexdigest()
    except OSError:
        return False
    return _matches_revision(digest, revision)


def read_verified_wav(path: Path, revision: str) -> Optional[bytes]:
    """Return the exact WAV bytes or None for a digest mismatch. Propagate I/O errors."""
    audio = path.read_bytes()
    if _matches_revision(sha256(audio).hexdigest(), revision):
        return audio
    return None


def _matches_revision(digest: str, revision: str) -> bool:
    return compare_digest(digest.encode(), revision.encode())
