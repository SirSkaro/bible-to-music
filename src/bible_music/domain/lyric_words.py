"""Word boundaries and spelling shared by arranged and heard lyrics."""

from itertools import pairwise
from unicodedata import category, normalize


def lyric_words(text: str) -> tuple[str, ...]:
    """Find words before case folding can introduce marks inside them, as in İsa."""
    words: list[str] = []
    word = ""
    # The trailing space gives the last character a neighbor for the join check.
    for char, following in pairwise(normalize("NFKC", text) + " "):
        if char.isalnum() or (word and _continues_word(char, following)):
            word += char
        elif word:
            words.append(word)
            word = ""
    if word:
        words.append(word)
    return tuple(words)


def _continues_word(char: str, following: str) -> bool:
    return category(char).startswith("M") or (char in "'’-" and following.isalnum())


def normalize_lyric_spelling(word: str) -> str:
    """Compare a whole word regardless of Unicode form, case or apostrophe style."""
    return normalize("NFKC", word).casefold().replace("’", "'")


def transcribed_words(text: str) -> tuple[str, ...]:
    """Report each word in a transcription using its comparable spelling."""
    return tuple(normalize_lyric_spelling(word) for word in lyric_words(text))
