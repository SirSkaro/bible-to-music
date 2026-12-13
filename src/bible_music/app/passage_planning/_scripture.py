import re

from bible_music.domain.passage_plan import BibleEdition
from bible_music.domain.scripture import ScriptureRange, ScriptureWord
from bible_music.domain.scripture_parsing import (
    InvalidScripturePaste,
    ScriptureParsingStrategy,
    map_scripture_words,
)

from .errors import InvalidSourceEndpoint, PassageNotFound
from .ports.outbound import ScriptureLookup

_PARTIAL_VERSE_END = re.compile(r"\d\s*:\s*\d+(?:\s*[-–—]\s*\d+)?a$", re.IGNORECASE)


def _resolve_passage(
    scripture: ScriptureLookup,
    parser: ScriptureParsingStrategy,
    translation: str,
    reference: str,
    text: str,
    edition_id: str,
    source_stop: int | None,
) -> tuple[BibleEdition, ScriptureRange, range | None]:
    if not translation.strip():
        raise InvalidScripturePaste("Enter the translation of the pasted Scripture.")
    reference = reference.strip()
    partial_verse = _PARTIAL_VERSE_END.search(reference) is not None
    try:
        expected = scripture.resolve(reference[:-1] if partial_verse else reference)
    except KeyError:
        raise PassageNotFound(f"Passage {reference!r} was not found.") from None
    words = map_scripture_words(expected, parser.parse(text, expected))
    stop = len(words) if source_stop is None else source_stop
    if not 0 < stop <= len(words):
        raise InvalidSourceEndpoint("Choose a source endpoint in the pasted Scripture.")
    partial_verse_ends = _partial_verse_ends(words) if partial_verse else None
    if (
        partial_verse_ends is not None
        and source_stop is not None
        and source_stop not in partial_verse_ends
    ):
        raise InvalidSourceEndpoint(
            "Choose a word inside the final verse of the range."
        )
    return (
        BibleEdition(edition_id, words),
        ScriptureRange(edition_id, 0, stop),
        partial_verse_ends,
    )


def _partial_verse_ends(words: tuple[ScriptureWord, ...]) -> range:
    previous_end = next(
        (
            position
            for position in reversed(range(1, len(words)))
            if words[position - 1].verse_end
        ),
        0,
    )
    return range(previous_end + 1, len(words))
