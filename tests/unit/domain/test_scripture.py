from dataclasses import FrozenInstanceError

import pytest

from bible_music.domain.scripture import (
    ScriptureRange,
    ScriptureText,
    ScriptureWord,
    VerseReference,
)

pytestmark = [pytest.mark.unit, pytest.mark.q1]


@pytest.mark.parametrize("offsets", [(-1, 1), (2, 2), (3, 2)])
def test_scripture_range_requires_a_nonempty_range_of_word_offsets(
    offsets: tuple[int, int],
) -> None:
    with pytest.raises(ValueError, match="ordered nonnegative"):
        ScriptureRange("edition", *offsets)


def test_scripture_range_can_start_at_the_edition_first_word() -> None:
    scripture = ScriptureRange("edition", 0, 1)
    assert scripture.contains(ScriptureRange("edition", 0, 1))
    assert scripture.contains(ScriptureRange(b"edition".decode(), 0, 1))
    assert not scripture.contains(ScriptureRange("earlier", 0, 1))
    assert not scripture.contains(ScriptureRange("other", 0, 1))


def test_scripture_range_contains_only_spans_inside_its_edition_bounds() -> None:
    scripture = ScriptureRange("edition", 5, 9)
    assert scripture.contains(ScriptureRange("edition", 6, 8))
    assert not scripture.contains(ScriptureRange("edition", 4, 8))
    assert not scripture.contains(ScriptureRange("edition", 6, 10))


@pytest.mark.parametrize(
    ("translation", "paste", "words"),
    [
        (" ", "1 Sing.", (ScriptureWord("Sing.", "Titus 1:1"),)),
        ("Studio translation", " ", (ScriptureWord("Sing.", "Titus 1:1"),)),
        ("Studio translation", "1 Sing.", ()),
    ],
)
def test_saved_scripture_needs_translation_paste_and_mapped_words(
    translation: str, paste: str, words: tuple[ScriptureWord, ...]
) -> None:
    with pytest.raises(
        ValueError, match="needs a translation, a paste and mapped words"
    ):
        ScriptureText(translation, paste, words)


def test_saved_scripture_and_its_verse_reference_are_immutable() -> None:
    reference = VerseReference("Titus", 1, 1)
    scripture = ScriptureText(
        "Studio translation", "1 Sing.", (ScriptureWord("Sing.", reference.label),)
    )
    with pytest.raises(FrozenInstanceError):
        scripture.paste = "1 Rest."
    with pytest.raises(FrozenInstanceError):
        reference.verse = 2
