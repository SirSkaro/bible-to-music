"""Resolve a take's audio revision independently of its replay manifest."""

from hashlib import file_digest
from hmac import compare_digest
from pathlib import Path
from typing import Optional

from bible_music.domain.take import AudioRevisionRef


class LocalAudioFiles:
    """Remember candidate paths and verify the exact revision when needed."""

    def __init__(self) -> None:
        self._locations: dict[AudioRevisionRef, dict[Path, None]] = {}

    def remember(self, revision: AudioRevisionRef, path: Path) -> None:
        locations = self._locations.setdefault(revision, {})
        locations.pop(path, None)
        locations[path] = None

    def find(self, revision: AudioRevisionRef) -> Optional[Path]:
        for candidate in reversed(self._locations.get(revision, {})):
            if _matches(candidate, revision.revision):
                return candidate
        return None

    def attach(self, revision: AudioRevisionRef, path: Path) -> None:
        location = path.resolve()
        if not _matches(location, revision.revision):
            raise ValueError(
                "The selected WAV is unavailable or does not match this audio revision."
            )
        self.remember(revision, location)


def _matches(path: Path, revision: str) -> bool:
    try:
        with path.open("rb") as wav:
            digest = file_digest(wav, "sha256").hexdigest()
    except OSError:
        return False
    return compare_digest(digest.encode(), revision.encode())
