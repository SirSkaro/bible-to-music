"""Requests that record take review evidence."""

from dataclasses import dataclass

from bible_music.domain.take import AudioRevisionRef


@dataclass(frozen=True)
class ListenToTakeCommand:
    audio_revision: AudioRevisionRef
