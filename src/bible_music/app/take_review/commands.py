"""Commands for repairing and reviewing takes and exporting recordings."""

from dataclasses import dataclass

from bible_music.domain.take import AudioRevisionRef


@dataclass(frozen=True)
class ListenToTakeCommand:
    audio_revision: AudioRevisionRef


@dataclass(frozen=True)
class RegisterRepairCommand:
    parent: AudioRevisionRef
    source: str
    join_cues_ms: tuple[int, ...]


@dataclass(frozen=True)
class ExportWavCommand:
    audio_revision: AudioRevisionRef
    destination: str
