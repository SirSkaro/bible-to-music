import pytest

from bible_music.app.passage_planning.mapping.scripture import (
    scripture_reference,
    source_passage_reference,
)
from bible_music.domain.scripture import ScriptureWord

pytestmark = [pytest.mark.unit, pytest.mark.q1]


@pytest.mark.parametrize(
    ("first_verse", "last_verse", "last_is_verse_end", "label"),
    [
        ("Titus 1:1", "Titus 1:2", False, "Titus 1:1–2a"),
        ("Titus 1:9", "Titus 1:10", True, "Titus 1:9–10"),
        ("Titus 1:15", "Titus 2:1", False, "Titus 1:15–2:1a"),
    ],
    ids=["partial", "whole-verse", "chapter-crossing"],
)
def test_source_reference_describes_the_selected_extent(
    first_verse: str, last_verse: str, last_is_verse_end: bool, label: str
) -> None:
    words = (
        ScriptureWord("Sing.", first_verse, verse_end=True),
        ScriptureWord("Listen", last_verse),
        ScriptureWord("again.", last_verse, verse_end=last_is_verse_end),
    )

    assert source_passage_reference(words) == label


def test_a_whole_verse_is_labeled_by_its_reference() -> None:
    words = (
        ScriptureWord("Sing.", "Titus 1:15", verse_end=True),
        ScriptureWord("Rest", "Titus 1:16"),
        ScriptureWord("now.", "Titus 1:16", verse_end=True),
    )

    assert scripture_reference(words, 1, 3) == "Titus 1:16"


@pytest.mark.parametrize(
    ("first_reference", "last_reference", "label"),
    [
        ("Luke 10:9", "Luke 10:10", "Luke 10:9 word 2–10 word 2"),
        ("Luke 9:62", "Luke 10:1", "Luke 9:62 word 2–10:1 word 2"),
        ("Titus 1:16", "Titus 2:1", "Titus 1:16 word 2–2:1 word 2"),
        ("Exodus 40:38", "Leviticus 1:1", "Exodus 40:38 word 2–Leviticus 1:1 word 2"),
        ("Titus 3:15", "Philemon 1:1", "Titus 3:15 word 2–Philemon 1:1 word 2"),
    ],
)
def test_partial_verses_show_word_offsets_at_both_ends_of_a_song_passage(
    first_reference: str, last_reference: str, label: str
) -> None:
    words = (
        ScriptureWord("At", first_reference),
        ScriptureWord("dawn", first_reference),
        ScriptureWord("we", first_reference),
        ScriptureWord("sang.", first_reference, verse_end=True),
        ScriptureWord("At", last_reference),
        ScriptureWord("night", last_reference),
        ScriptureWord("we", last_reference),
        ScriptureWord("listened.", last_reference, verse_end=True),
    )

    assert scripture_reference(words, 1, 6) == label
