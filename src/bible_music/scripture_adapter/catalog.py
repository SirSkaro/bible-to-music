"""Resolve references against the bundled chapter and verse numbering."""

import re
from collections.abc import Iterable
from functools import cache
from gzip import decompress
from importlib.resources import files

from bible_music.domain.scripture import VerseReference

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


class ScriptureReferenceIndex:
    def resolve(self, reference: str) -> tuple[VerseReference, ...]:
        verses, references = _load_index()
        first, separator, last = _normalized(reference).partition("-")
        first = first.strip()
        start, stop = references[first]
        if separator:
            end_start, stop = references[_expand_endpoint(first, last.strip())]
            if end_start < start:
                raise KeyError(reference)
        return verses[start:stop]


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


@cache
def _load_index() -> tuple[tuple[VerseReference, ...], dict[str, tuple[int, int]]]:
    resource = files(__package__).joinpath("eng-web_vpl.txt.gz")
    lines = decompress(resource.read_bytes()).decode("utf-8").splitlines()
    return _index_verses(lines)


def _index_verses(
    lines: Iterable[str],
) -> tuple[tuple[VerseReference, ...], dict[str, tuple[int, int]]]:
    verses: list[VerseReference] = []
    index: dict[str, tuple[int, int]] = {}
    for start, line in enumerate(lines):
        code, position, _ = line.split(" ", 2)
        book = _BOOK_NAMES[code]
        chapter, _, verse = position.partition(":")
        verses.append(VerseReference(book, int(chapter), int(verse)))
        stop = start + 1
        for alias in (book, code, *_BOOK_ALIASES.get(code, ())):
            key = alias.casefold()
            index[f"{key} {position}"] = (start, stop)
            for scope in (key, f"{key} {chapter}"):
                scope_start, _ = index.get(scope, (start, stop))
                index[scope] = (scope_start, stop)
    return tuple(verses), index
