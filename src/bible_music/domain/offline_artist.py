"""A deterministic local artist using simple musical forms."""

import re
from dataclasses import replace
from math import ceil

from .arrangement import LyricPlacement, Placement, RefrainPlacement, ScriptureUse
from .artist_proposal import ArtistProposal
from .creative_direction import Authority, Latitude, ProducerBrief, Structure
from .scripture import ScriptureRange, SongPassage

_TREATMENTS = {
    Latitude.NARROW: ("Acoustic folk", Structure.VERSE, "Keep one steady melody."),
    Latitude.BALANCED: (
        "Chamber folk",
        Structure.TERMINAL,
        "Build gently toward the final phrase.",
    ),
    Latitude.WIDE: (
        "Gospel soul",
        Structure.REPEATED,
        "Explore syncopation and contrasting dynamics.",
    ),
}


class OfflineArtist:
    def propose(
        self, song: SongPassage, words: tuple[str, ...], brief: ProducerBrief
    ) -> ArtistProposal:
        style, form, expression = _TREATMENTS[brief.latitude]
        structure = brief.fixed_structure or _guided_form(brief.structure.text, form)
        genre = brief.fixed_genre or _guided_genre(brief.genre.text, style)
        match brief.prompt.authority:
            case Authority.FIXED:
                prompt = brief.prompt.text
            case _:
                prompt = (
                    f"Genre: {genre}\nStructure: {structure.value}\n"
                    f"Sing the arranged words exactly as written with clear diction. {expression}"
                )
                for direction in (brief.structure, brief.genre, brief.prompt):
                    match direction.authority:
                        case Authority.GUIDED:
                            prompt = f"{prompt}\n{direction.text}"
        return ArtistProposal(
            structure,
            genre,
            prompt,
            _placements(song.scripture, words, structure, brief.refrain),
        )


def _guided_form(text: str, default: Structure) -> Structure:
    hint = text.casefold()
    for words, form in (
        (("no chorus", "verse only", "without a chorus"), Structure.VERSE),
        (("shared refrain", "custom refrain"), Structure.REFRAIN),
        (("no repeat", "once", "single", "one chorus"), Structure.TERMINAL),
        (("repeat",), Structure.REPEATED),
        (("chorus",), Structure.TERMINAL),
    ):
        if any(word in hint for word in words):
            return form
    return default


def _guided_genre(text: str, default: str) -> str:
    style = re.search(
        r"\b(acoustic folk|folk|gospel|EDM|jazz|blues|rock|pop|soul|country|classical|hymn)\b",
        text,
        re.IGNORECASE,
    )
    return style.group() if style else text.strip() or default


def _placements(
    source: ScriptureRange, words: tuple[str, ...], structure: Structure, refrain: str
) -> tuple[Placement, ...]:
    size = ceil(len(words) / 3)
    match structure:
        case Structure.VERSE:
            return (LyricPlacement("Verse", "Lead", source),)
        case Structure.REFRAIN:
            return (
                LyricPlacement("Verse", "Lead", source),
                RefrainPlacement("Refrain", "Lead", refrain),
            )
        case Structure.REPEATED:
            cut = source.start + size
            opening = LyricPlacement(
                "Chorus", "Lead", ScriptureRange(source.edition, source.start, cut)
            )
            verse = _verse(source.edition, cut, source.stop)
            return (opening, *verse, replace(opening, origin=ScriptureUse.REPEAT))
        case Structure.TERMINAL:
            cut = source.stop - size
            verse = _verse(source.edition, source.start, cut)
            chorus = ScriptureRange(source.edition, cut, source.stop)
            return (*verse, LyricPlacement("Chorus", "Lead", chorus))


def _verse(edition: str, start: int, stop: int) -> tuple[LyricPlacement, ...]:
    if not range(start, stop):
        return ()
    return (LyricPlacement("Verse", "Lead", ScriptureRange(edition, start, stop)),)
