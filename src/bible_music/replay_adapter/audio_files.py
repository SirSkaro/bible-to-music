"""Resolve a take's audio revision independently of its replay manifest."""

from collections.abc import Callable, Iterator
from hashlib import file_digest, sha256
from hmac import compare_digest
from pathlib import Path
from typing import Optional

from bible_music.domain.take import AudioRevisionRef


class LocalAudioFiles:
    """Resolve and verify session and registered audio locations."""

    def __init__(
        self,
        registered_location: Optional[
            Callable[[AudioRevisionRef], Optional[str]]
        ] = None,
    ) -> None:
        self._locations: dict[AudioRevisionRef, dict[Path, None]] = {}
        self._registered_location = registered_location

    def remember(self, revision: AudioRevisionRef, path: Path) -> None:
        locations = self._locations.setdefault(revision, {})
        locations.pop(path, None)
        locations[path] = None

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

    def attach(self, revision: AudioRevisionRef, path: Path) -> None:
        location = path.resolve()
        if not wav_matches(location, revision.revision):
            raise ValueError(
                "The selected WAV is unavailable or does not match this audio revision."
            )
        self.remember(revision, location)

    def _candidates(self, revision: AudioRevisionRef) -> Iterator[Path]:
        yield from reversed(self._locations.get(revision, {}))
        lookup = self._registered_location
        if lookup is not None:
            location = lookup(revision)
            if location is not None:
                yield Path(location)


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
