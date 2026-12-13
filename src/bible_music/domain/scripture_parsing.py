"""Map a producer's paste to the verses selected for the source passage."""

import re
from collections.abc import Iterator
from typing import Protocol

from .scripture import ScriptureWord, VerseReference, WordEnding

_VERSE_MARKER = re.compile(r"(?<!\S)[0-9]+(?::[0-9]+)?(?=\s|$)")
_WORD_BOUNDARY = re.compile(r'\s+|(?<=[—–])(?=[“‘"(]*\w)')
_ABBREVIATIONS = frozenset({"dr.", "mr.", "mrs.", "ms.", "e.g.", "i.e."})


class InvalidScripturePaste(ValueError):
    """The supplied text could not be mapped to the requested verses."""


class ScriptureParsingStrategy(Protocol):
    def parse(self, text: str, expected: tuple[VerseReference, ...]) -> tuple[str, ...]:
        """Return one verse body per expected reference, in order, or raise InvalidScripturePaste."""
        ...


class GreedyScriptureParser:
    def parse(self, text: str, expected: tuple[VerseReference, ...]) -> tuple[str, ...]:
        if not expected:
            raise InvalidScripturePaste(
                "Choose a source passage before pasting its text."
            )
        text = text.strip()
        first = _VERSE_MARKER.match(text)
        qualified = first is not None and ":" in first[0]
        if first is None or first[0] != _marker_label(expected[0], qualified):
            raise InvalidScripturePaste(
                f"Expected verse {expected[0].label} at the start."
            )

        rest = _VERSE_MARKER.finditer(text, first.end())
        markers = (
            first,
            *_remaining_markers(rest, expected[1:], qualified),
        )
        stops = (*(marker.start() for marker in markers[1:]), len(text))
        return tuple(
            text[marker.end() : stop].strip()
            for marker, stop in zip(markers, stops, strict=True)
        )


def map_scripture_words(
    expected: tuple[VerseReference, ...], verse_bodies: tuple[str, ...]
) -> tuple[ScriptureWord, ...]:
    return tuple(
        word
        for verse, body in zip(expected, verse_bodies, strict=True)
        for word in _words_in_verse(verse, body)
    )


def _words_in_verse(verse: VerseReference, body: str) -> tuple[ScriptureWord, ...]:
    display_words = tuple(
        token for token in _WORD_BOUNDARY.split(body) if re.search(r"\w", token)
    )
    if not display_words:
        raise InvalidScripturePaste(f"Verse {verse.label} needs text after its marker.")
    return tuple(
        ScriptureWord(
            token, verse.label, _ending(token), index == len(display_words) - 1
        )
        for index, token in enumerate(display_words)
    )


def _remaining_markers(
    matches: Iterator[re.Match[str]],
    expected: tuple[VerseReference, ...],
    qualified: bool,
) -> Iterator[re.Match[str]]:
    for verse in expected:
        label = _marker_label(verse, qualified)
        marker = next((match for match in matches if match[0] == label), None)
        if marker is None:
            raise InvalidScripturePaste(
                f"Expected verse {verse.label} in the pasted text."
            )
        yield marker


def _marker_label(reference: VerseReference, qualified: bool) -> str:
    if qualified:
        return f"{reference.chapter}:{reference.verse}"
    return str(reference.verse)


def _ending(word: str) -> WordEnding:
    content = word.rstrip("”’\"')]}»")
    if content.endswith(";"):
        return WordEnding.SEMICOLON
    if content.endswith((".", "!", "?")) and content.casefold() not in _ABBREVIATIONS:
        return WordEnding.SENTENCE
    return WordEnding.OTHER
