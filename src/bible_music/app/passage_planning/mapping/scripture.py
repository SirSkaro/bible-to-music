"""Describe stored Scripture ranges by their verse and word positions."""

from bible_music.domain.scripture import ScriptureWord


def source_passage_reference(words: tuple[ScriptureWord, ...]) -> str:
    first, last = words[0].verse, words[-1]
    reference = (
        first
        if first == last.verse
        else f"{first}–{_short_endpoint(first, last.verse)}"
    )
    return reference if last.verse_end else f"{reference}a"


def scripture_reference(words: tuple[ScriptureWord, ...], start: int, stop: int) -> str:
    first, last = words[start], words[stop - 1]
    first_number = _word_in_verse(words, start)
    if first.verse == last.verse:
        if first_number == 1 and last.verse_end:
            return first.verse
        return f"{first.verse} (words {first_number}–{first_number + stop - start - 1})"

    first_reference = first.verse
    last_reference = _short_endpoint(first.verse, last.verse)
    if first_number != 1:
        first_reference = f"{first_reference} word {first_number}"
    if not last.verse_end:
        last_reference = f"{last_reference} word {_word_in_verse(words, stop - 1)}"
    return f"{first_reference}–{last_reference}"


def _word_in_verse(words: tuple[ScriptureWord, ...], index: int) -> int:
    for previous in reversed(range(index)):
        if words[previous].verse_end:
            return index - previous
    return index + 1


def _short_endpoint(first: str, last: str) -> str:
    first_book, _, first_position = first.rpartition(" ")
    last_book, _, last_position = last.rpartition(" ")
    if first_book != last_book:
        return last
    first_chapter, _, _ = first_position.partition(":")
    last_chapter, _, last_verse = last_position.partition(":")
    return last_verse if first_chapter == last_chapter else last_position
