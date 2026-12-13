from bible_music.domain.passage_plan import BibleEdition
from bible_music.domain.scripture import ScriptureRange
from bible_music.domain.scripture_parsing import (
    InvalidScripturePaste,
    ScriptureParsingStrategy,
    map_scripture_words,
)

from .errors import PassageNotFound
from .ports.outbound import ScriptureLookup


def _resolve_passage(
    scripture: ScriptureLookup,
    parser: ScriptureParsingStrategy,
    translation: str,
    reference: str,
    text: str,
    edition_id: str,
) -> tuple[BibleEdition, ScriptureRange]:
    if not translation.strip():
        raise InvalidScripturePaste("Enter the translation of the pasted Scripture.")
    try:
        expected = scripture.resolve(reference)
    except KeyError:
        raise PassageNotFound(f"Passage {reference!r} was not found.") from None
    words = map_scripture_words(expected, parser.parse(text, expected))
    return BibleEdition(edition_id, words), ScriptureRange(edition_id, 0, len(words))
