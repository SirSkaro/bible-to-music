"""Render approved lyrics for offline inspection. No transport or credentials."""

from bible_music.app.generation.ports.outbound import VocalArtist
from bible_music.domain.arrangement import Arrangement
from bible_music.domain.generation_request import GenerationRequest, GeneratorIdentity

from .o2 import render_lyrics, vocal_preference

O2 = GeneratorIdentity("mureka", "song", "mureka-o2")


class MurekaPreparation:
    def __init__(self, artist: VocalArtist) -> None:
        self._artist = artist

    def identity(self) -> GeneratorIdentity:
        return O2

    def performance_count(self) -> int:
        # Exercise the documented default explicitly until the minimum is known.
        return 2

    def prepare(self, approval: Arrangement) -> GenerationRequest:
        lyrics = render_lyrics(approval, lyric_limit=5000, prompt_limit=1024)
        vocal = vocal_preference(approval, self._artist)
        return GenerationRequest(
            approval.revision,
            O2,
            lyrics,
            approval.treatment.prompt,
            f"Vocal preference · {vocal}",
            lead_vocal=vocal,
        )
