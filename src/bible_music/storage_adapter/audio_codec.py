"""The storage adapter's codec contract for complete WAV files."""

from typing import Protocol


class AudioCodecError(RuntimeError):
    """The recording could not be encoded or decoded."""


class AudioCodec(Protocol):
    """Convert between complete WAV files and stored bytes."""

    def encode(self, wav: bytes) -> bytes:
        """Encode a WAV, raising AudioCodecError if it cannot be stored."""
        ...

    def decode(self, payload: bytes) -> bytes:
        """Restore the original WAV, raising AudioCodecError on failure."""
        ...
