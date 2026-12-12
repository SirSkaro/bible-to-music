"""Resolve word ranges in the bundled World English Bible Classic."""

import re
from collections.abc import Iterable
from functools import cache
from gzip import decompress
from importlib.resources import files

from bible_music.domain.passage_plan import BibleEdition, ScriptureWord, WordEnding
from bible_music.domain.scripture import ScriptureRange

WORLD_ENGLISH_BIBLE_EDITION_ID = "eng-web-classic-2026-12-07"

_BOOK_NAMES = {
    "GEN": "Genesis",
    "EXO": "Exodus",
    "LEV": "Leviticus",
    "NUM": "Numbers",
    "DEU": "Deuteronomy",
    "JOS": "Joshua",
    "JDG": "Judges",
    "RUT": "Ruth",
    "1SA": "1 Samuel",
    "2SA": "2 Samuel",
    "1KI": "1 Kings",
    "2KI": "2 Kings",
    "1CH": "1 Chronicles",
    "2CH": "2 Chronicles",
    "EZR": "Ezra",
    "NEH": "Nehemiah",
    "EST": "Esther",
    "JOB": "Job",
    "PSA": "Psalms",
    "PRO": "Proverbs",
    "ECC": "Ecclesiastes",
    "SOL": "Song of Solomon",
    "ISA": "Isaiah",
    "JER": "Jeremiah",
    "LAM": "Lamentations",
    "EZE": "Ezekiel",
    "DAN": "Daniel",
    "HOS": "Hosea",
    "JOE": "Joel",
    "AMO": "Amos",
    "OBA": "Obadiah",
    "JON": "Jonah",
    "MIC": "Micah",
    "NAH": "Nahum",
    "HAB": "Habakkuk",
    "ZEP": "Zephaniah",
    "HAG": "Haggai",
    "ZEC": "Zechariah",
    "MAL": "Malachi",
    "TOB": "Tobit",
    "JDT": "Judith",
    "ESG": "Greek Esther",
    "WIS": "Wisdom",
    "SIR": "Sirach",
    "BAR": "Baruch",
    "1MA": "1 Maccabees",
    "2MA": "2 Maccabees",
    "1ES": "1 Esdras",
    "PRM": "Prayer of Manasseh",
    "PSX": "Psalm 151",
    "3MA": "3 Maccabees",
    "4ES": "2 Esdras",
    "4MA": "4 Maccabees",
    "DNG": "Greek Daniel",
    "MAT": "Matthew",
    "MAR": "Mark",
    "LUK": "Luke",
    "JOH": "John",
    "ACT": "Acts",
    "ROM": "Romans",
    "1CO": "1 Corinthians",
    "2CO": "2 Corinthians",
    "GAL": "Galatians",
    "EPH": "Ephesians",
    "PHI": "Philippians",
    "COL": "Colossians",
    "1TH": "1 Thessalonians",
    "2TH": "2 Thessalonians",
    "1TI": "1 Timothy",
    "2TI": "2 Timothy",
    "TIT": "Titus",
    "PHM": "Philemon",
    "HEB": "Hebrews",
    "JAM": "James",
    "1PE": "1 Peter",
    "2PE": "2 Peter",
    "1JO": "1 John",
    "2JO": "2 John",
    "3JO": "3 John",
    "JUD": "Jude",
    "REV": "Revelation",
}

_BOOK_ALIASES = {
    "PSA": ("Psalm",),
    "SOL": ("Song of Songs",),
}
_VERSE_REFERENCE = re.compile(r"(.+) (\d+):(\d+)")
_CHAPTER_REFERENCE = re.compile(r"(.+) (\d+)")
_LOCAL_ENDPOINT = re.compile(r"\d+(?::\d+)?")
_WORD_BOUNDARY = re.compile(r'\s+|(?<=[—–])(?=[“‘"(]*\w)')


class WorldEnglishBible:
    def resolve(
        self, edition_id: str, reference: str
    ) -> tuple[BibleEdition, ScriptureRange]:
        _require_edition(edition_id)
        edition, references = _load_edition()
        first, separator, last = _normalized(reference).partition("-")
        first = first.strip()
        start, stop = references[first]
        if separator:
            end_start, stop = references[_expand_endpoint(first, last.strip())]
            if end_start < start:
                raise KeyError(reference)
        return edition, ScriptureRange(edition.id, start, stop)

    def reference_for(self, edition_id: str, scripture: ScriptureRange) -> str:
        _require_edition(edition_id)
        edition, references = _load_edition()
        if scripture.edition != edition_id or scripture.stop > len(edition.words):
            raise KeyError(scripture)
        first = edition.words[scripture.start].verse
        last_word = edition.words[scripture.stop - 1]
        last = last_word.verse
        verse_start, _ = references[_normalized(first)]
        first_word_number = scripture.start - verse_start + 1
        if first == last:
            if scripture.start == verse_start and last_word.verse_end:
                return first
            return f"{first} (words {first_word_number}–{scripture.stop - verse_start})"
        last_start, _ = references[_normalized(last)]
        endpoint = _short_endpoint(first, last)
        if scripture.start != verse_start:
            first = f"{first} word {first_word_number}"
        if not last_word.verse_end:
            endpoint = f"{endpoint} word {scripture.stop - last_start}"
        return f"{first}–{endpoint}"


def _require_edition(edition_id: str) -> None:
    if edition_id != WORLD_ENGLISH_BIBLE_EDITION_ID:
        raise KeyError(edition_id)


def _normalized(reference: str) -> str:
    reference = reference.replace("–", "-").replace("—", "-")
    return re.sub(r"\s*:\s*", ":", " ".join(reference.casefold().split()))


def _expand_endpoint(first: str, last: str) -> str:
    if not _LOCAL_ENDPOINT.fullmatch(last):
        return last
    verse = _VERSE_REFERENCE.fullmatch(first)
    if verse:
        if ":" in last:
            return f"{verse[1]} {last}"
        return f"{verse[1]} {verse[2]}:{last}"
    chapter = _CHAPTER_REFERENCE.fullmatch(first)
    if chapter:
        return f"{chapter[1]} {last}"
    return last


def _short_endpoint(first: str, last: str) -> str:
    first_book, _, first_position = first.rpartition(" ")
    last_book, _, last_position = last.rpartition(" ")
    if first_book != last_book:
        return last
    first_chapter, _, _ = first_position.partition(":")
    last_chapter, _, last_verse = last_position.partition(":")
    return last_verse if first_chapter == last_chapter else last_position


def _read_edition() -> tuple[BibleEdition, dict[str, tuple[int, int]]]:
    resource = files(__package__).joinpath("eng-web_vpl.txt.gz")
    lines = decompress(resource.read_bytes()).decode("utf-8").splitlines()
    words, index = _index_verses(lines)
    return BibleEdition(WORLD_ENGLISH_BIBLE_EDITION_ID, words), index


_load_edition = cache(_read_edition)


def _index_verses(
    lines: Iterable[str],
) -> tuple[tuple[ScriptureWord, ...], dict[str, tuple[int, int]]]:
    words: list[ScriptureWord] = []
    index: dict[str, tuple[int, int]] = {}
    for line in lines:
        code, position, text = line.split(" ", 2)
        display_words = _display_words(text)
        if not display_words:
            continue
        book = _BOOK_NAMES[code]
        start = len(words)
        verse = f"{book} {position}"
        last = len(display_words) - 1
        words.extend(
            ScriptureWord(word, verse, _ending(word), number == last)
            for number, word in enumerate(display_words)
        )
        stop = len(words)
        chapter, _, _ = position.partition(":")
        for alias in (book, code, *_BOOK_ALIASES.get(code, ())):
            key = alias.casefold()
            index[f"{key} {position}"] = (start, stop)
            for scope in (key, f"{key} {chapter}"):
                scope_start, _ = index.get(scope, (start, stop))
                index[scope] = (scope_start, stop)
    return tuple(words), index


def _display_words(text: str) -> tuple[str, ...]:
    normalized = text.replace("\u00a0”", "”").strip()
    return tuple(
        word for word in _WORD_BOUNDARY.split(normalized) if re.search(r"\w", word)
    )


def _ending(word: str) -> WordEnding:
    content = word.rstrip("”’\"')]}»")
    if content.endswith(";"):
        return WordEnding.SEMICOLON
    if content.endswith((".", "!", "?")):
        return WordEnding.SENTENCE
    return WordEnding.OTHER
