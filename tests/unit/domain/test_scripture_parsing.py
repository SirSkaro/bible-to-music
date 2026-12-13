import pytest

from bible_music.domain.scripture import ScriptureWord, VerseReference, WordEnding
from bible_music.domain.scripture_parsing import (
    GreedyScriptureParser,
    InvalidScripturePaste,
    map_scripture_words,
)

pytestmark = [pytest.mark.unit, pytest.mark.q2]


def test_parse_a_single_paste_across_a_chapter_boundary() -> None:
    references = (
        VerseReference("Titus", 1, 15),
        VerseReference("Titus", 1, 16),
        VerseReference("Titus", 2, 1),
    )

    verses = GreedyScriptureParser().parse(
        "  15 At dawn 12 singers gathered 16 beside the river;\n1 then they sang.  ",
        references,
    )

    assert verses == (
        "At dawn 12 singers gathered",
        "beside the river;",
        "then they sang.",
    )


def test_qualified_verse_markers_allow_editing_a_greedy_mapping() -> None:
    references = (VerseReference("Titus", 1, 5), VerseReference("Titus", 1, 6))

    verses = GreedyScriptureParser().parse(
        "1:5 Sing for 6 days.\n1:6 Then rest.", references
    )

    assert verses == ("Sing for 6 days.", "Then rest.")


def test_mapped_words_preserve_abbreviations_and_quoted_endings() -> None:
    reference = VerseReference("Titus", 1, 1)

    assert map_scripture_words((reference,), ("Dr. Vale said—“Ready?”",)) == (
        ScriptureWord("Dr.", "Titus 1:1"),
        ScriptureWord("Vale", "Titus 1:1"),
        ScriptureWord("said—", "Titus 1:1"),
        ScriptureWord("“Ready?”", "Titus 1:1", WordEnding.SENTENCE, True),
    )


def test_a_marker_without_words_cannot_count_as_a_verse() -> None:
    with pytest.raises(InvalidScripturePaste, match="Verse Titus 1:1 needs text"):
        map_scripture_words((VerseReference("Titus", 1, 1),), ("",))


@pytest.mark.parametrize("text", ["", "14 Sing.", "16 Sing."])
def test_the_paste_must_start_at_the_first_requested_verse(text: str) -> None:
    expected = (VerseReference("Titus", 1, 15), VerseReference("Titus", 1, 16))
    with pytest.raises(
        InvalidScripturePaste, match="Expected verse Titus 1:15 at the start"
    ):
        GreedyScriptureParser().parse(text, expected)


def test_a_strategy_must_supply_one_body_per_expected_verse() -> None:
    expected = (VerseReference("Titus", 1, 15), VerseReference("Titus", 1, 16))
    with pytest.raises(ValueError, match="shorter"):
        map_scripture_words(expected, ("Sing;",))
