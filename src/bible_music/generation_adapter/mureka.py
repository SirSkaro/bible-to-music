"""Render approved lyrics for offline inspection. No transport or credentials."""

from bible_music.app.generation.errors import GenerationRejected
from bible_music.app.generation.ports.outbound import VocalArtist
from bible_music.domain.arrangement import Arrangement, RefrainPlacement, ScriptureEcho
from bible_music.domain.generation_request import GenerationRequest, GeneratorIdentity

_O2 = GeneratorIdentity("mureka", "song", "mureka-o2")


def _check_length(field: str, text: str, limit: int) -> None:
    if len(text) > limit:
        raise GenerationRejected(
            f"Mureka O2 {field} contains {len(text)} characters. The limit is {limit}. "
            "Revise and approve the arrangement before preparing again."
        )


def _lyrics(approval: Arrangement) -> str:
    sequence = approval.lyrics
    if sequence.has_overlaps:
        raise GenerationRejected("Mureka O2 cannot direct simultaneous vocal lines.")
    if any(
        isinstance(line.origin, ScriptureEcho) for line in sequence.scripture_placements
    ):
        raise GenerationRejected("Mureka O2 cannot direct a Scripture echo.")
    lines: list[str] = []
    in_verse = False
    for index, line in enumerate(sequence.placements):
        if line.voice != "Lead":
            raise GenerationRejected(
                "Mureka O2 supports only the Lead voice in this preview."
            )
        section = line.section.capitalize()
        verse = section == "Verse"
        if not (verse and in_verse):
            if lines:
                lines.append("")
            lines.append(f"[{section}]")
        words = (
            line.text
            if isinstance(line, RefrainPlacement)
            else " ".join(sequence.placement_words(index))
        )
        lines.append(words)
        in_verse = verse
    return "\n".join(lines)


class MurekaPreparation:
    def __init__(self, artist: VocalArtist) -> None:
        self._artist = artist

    def identity(self) -> GeneratorIdentity:
        return _O2

    def performance_count(self) -> int:
        # Exercise the documented default explicitly until the minimum is known.
        return 2

    def prepare(self, approval: Arrangement) -> GenerationRequest:
        _check_length("prompt", approval.treatment.prompt, 1024)
        lyrics = _lyrics(approval)
        _check_length("lyrics", lyrics, 5000)
        vocal = self._artist.lead_vocal(approval)
        if vocal not in ("female", "male"):
            raise GenerationRejected(
                "Mureka O2 needs a female or male vocal preference."
            )
        return GenerationRequest(
            approval.revision,
            _O2,
            lyrics,
            approval.treatment.prompt,
            f"Vocal preference · {vocal}",
            lead_vocal=vocal,
        )
