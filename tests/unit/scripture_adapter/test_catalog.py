import pytest

from bible_music.domain.scripture import VerseReference
from bible_music.scripture_adapter.catalog import ScriptureReferenceIndex

pytestmark = [pytest.mark.unit, pytest.mark.q1]


@pytest.mark.parametrize(
    ("reference", "first", "last", "verse_count"),
    [
        ("Titus", "Titus 1:1", "Titus 3:15", 46),
        ("Titus 2", "Titus 2:1", "Titus 2:15", 15),
        ("Titus 1:1–1", "Titus 1:1", "Titus 1:1", 1),
        (" titus 1 : 15 – 2 : 3 ", "Titus 1:15", "Titus 2:3", 5),
        ("TIT 2–3", "Titus 2:1", "Titus 3:15", 30),
        ("Titus 3:15—Philemon 1:2", "Titus 3:15", "Philemon 1:2", 3),
        ("Psalm 23:1", "Psalms 23:1", "Psalms 23:1", 1),
        ("Greek Esther 1:1", "Greek Esther 1:1", "Greek Esther 1:1", 1),
    ],
)
def test_resolve_inclusive_verse_anchors_offline(
    reference: str, first: str, last: str, verse_count: int
) -> None:
    verses = ScriptureReferenceIndex().resolve(reference)

    assert len(verses) == verse_count
    assert (verses[0].label, verses[-1].label) == (first, last)


@pytest.mark.parametrize(
    "reference",
    ["Titus 4", "Titus 1:18", "Titus 2:1–1:4", "Titus 1:2–1", "Titus–3"],
)
def test_reject_a_nonexistent_or_reversed_source_passage(reference: str) -> None:
    with pytest.raises(KeyError):
        ScriptureReferenceIndex().resolve(reference)


def test_return_verse_numbers_even_when_the_catalogs_source_has_no_wording() -> None:
    assert ScriptureReferenceIndex().resolve("Acts 8:36–38") == (
        VerseReference("Acts", 8, 36),
        VerseReference("Acts", 8, 37),
        VerseReference("Acts", 8, 38),
    )
