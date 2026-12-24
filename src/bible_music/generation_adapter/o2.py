"""Render O2 section markers and placements without changing the approved words."""

from bible_music.app.generation.errors import GenerationRejected
from bible_music.app.generation.ports.outbound import VocalArtist
from bible_music.domain.arrangement import Arrangement, RefrainPlacement, ScriptureEcho


def _check_length(field: str, text: str, limit: int) -> None:
    if len(text) > limit:
        raise GenerationRejected(
            f"Mureka O2 {field} contains {len(text)} characters. The limit is {limit}. "
            "Revise and approve the arrangement before preparing again."
        )


def render_lyrics(approval: Arrangement, *, lyric_limit: int, prompt_limit: int) -> str:
    _check_length("prompt", approval.treatment.prompt, prompt_limit)
    lyrics = _placements(approval)
    _check_length("lyrics", lyrics, lyric_limit)
    return lyrics


def vocal_preference(approval: Arrangement, artist: VocalArtist) -> str:
    vocal = artist.lead_vocal(approval)
    if vocal not in ("female", "male"):
        raise GenerationRejected("Mureka O2 needs a female or male vocal preference.")
    return vocal


def _placements(approval: Arrangement) -> str:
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
