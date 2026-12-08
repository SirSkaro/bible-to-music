"""Commands for take review and audio export."""

from dataclasses import dataclass

from bible_music.domain.take import AudioRevisionRef


@dataclass(frozen=True)
class ListenToTakeCommand:
    audio_revision: AudioRevisionRef


@dataclass(frozen=True)
class ExportWavCommand:
    audio_revision: AudioRevisionRef
    destination: str
