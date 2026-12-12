import pytest

from bible_music.domain.passage_plan import WordEnding
from bible_music.domain.scripture import ScriptureRange
from bible_music.scripture_adapter.web import (
    WORLD_ENGLISH_BIBLE_EDITION_ID,
    WorldEnglishBible,
)

pytestmark = [pytest.mark.unit, pytest.mark.q1]


def test_resolve_a_range_with_a_mid_sentence_verse_end() -> None:
    edition, scripture = WorldEnglishBible().resolve(
        WORLD_ENGLISH_BIBLE_EDITION_ID, "Titus 1:1–2"
    )

    words = edition.words[scripture.start : scripture.stop]
    assert words[0].text == "Paul,"
    assert words[0].verse == "Titus 1:1"
    assert [(word.verse, word.ending) for word in words if word.verse_end] == [
        ("Titus 1:1", WordEnding.OTHER),
        ("Titus 1:2", WordEnding.SEMICOLON),
    ]


@pytest.mark.parametrize(
    ("reference", "first_verse", "last_verse"),
    [
        ("Titus", "Titus 1:1", "Titus 3:15"),
        ("Titus 2", "Titus 2:1", "Titus 2:15"),
        ("Titus 1:1–1", "Titus 1:1", "Titus 1:1"),
        (" titus 1 : 4 – 2 : 3 ", "Titus 1:4", "Titus 2:3"),
        ("TIT 2–3", "Titus 2:1", "Titus 3:15"),
        ("Titus 3:15—Philemon 1:2", "Titus 3:15", "Philemon 1:2"),
        ("Psalm 23:1", "Psalms 23:1", "Psalms 23:1"),
        ("Greek Esther 1:1", "Greek Esther 1:1", "Greek Esther 1:1"),
    ],
)
def test_resolve_the_requested_inclusive_verse_anchors(
    reference: str, first_verse: str, last_verse: str
) -> None:
    edition, selected = WorldEnglishBible().resolve(
        WORLD_ENGLISH_BIBLE_EDITION_ID, reference
    )

    assert edition.id == WORLD_ENGLISH_BIBLE_EDITION_ID
    assert edition.words[selected.start].verse == first_verse
    assert edition.words[selected.stop - 1].verse == last_verse
    assert edition.words[selected.stop - 1].verse_end


@pytest.mark.parametrize(
    "reference",
    [
        "Titus 4",
        "Titus 1:18",
        "Titus 2:1–1:4",
        "Titus 1:2–1",
        "Titus–3",
        "Sirach 1:5",
    ],
)
def test_reject_a_nonexistent_or_reversed_source_passage(reference: str) -> None:
    with pytest.raises(KeyError):
        WorldEnglishBible().resolve(WORLD_ENGLISH_BIBLE_EDITION_ID, reference)


def test_reject_a_reference_in_an_unknown_edition() -> None:
    with pytest.raises(KeyError):
        WorldEnglishBible().resolve("unknown-edition", "Titus 1:1")


def test_use_the_value_of_the_edition_identifier() -> None:
    persisted_id = WORLD_ENGLISH_BIBLE_EDITION_ID.encode().decode()
    scripture = WorldEnglishBible()
    _, source = scripture.resolve(persisted_id, "Genesis 1:1")

    assert scripture.reference_for(persisted_id, source) == "Genesis 1:1"


def test_first_word_is_at_the_start_of_the_edition() -> None:
    edition, scripture = WorldEnglishBible().resolve(
        WORLD_ENGLISH_BIBLE_EDITION_ID, "Genesis 1:1"
    )

    assert scripture == ScriptureRange(WORLD_ENGLISH_BIBLE_EDITION_ID, 0, 10)
    assert edition.words[0].text == "In"
    assert edition.words[9].text == "earth."
    assert edition.words[9].ending is WordEnding.SENTENCE
    assert not any(word.verse_end for word in edition.words[:9])


def test_em_dash_separates_whole_words_and_publisher_rule_is_not_a_word() -> None:
    edition, scripture = WorldEnglishBible().resolve(
        WORLD_ENGLISH_BIBLE_EDITION_ID, "2 Maccabees 2:18"
    )

    words = [word.text for word in edition.words[scripture.start : scripture.stop]]
    assert words[6:8] == ["law—", "in"]
    assert words[-1] == "place."


def test_sentence_ending_before_closing_quotation_marks() -> None:
    edition, scripture = WorldEnglishBible().resolve(
        WORLD_ENGLISH_BIBLE_EDITION_ID, "1 Kings 18:8"
    )

    assert edition.words[scripture.stop - 1].ending is WordEnding.SENTENCE


def test_em_dash_can_separate_a_quoted_word() -> None:
    edition, scripture = WorldEnglishBible().resolve(
        WORLD_ENGLISH_BIBLE_EDITION_ID, "Proverbs 21:24"
    )

    words = tuple(word.text for word in edition.words[scripture.start : scripture.stop])
    assert words[4:6] == ("man—", "“Scoffer”")


@pytest.mark.parametrize(
    ("reference", "skip_first_words", "omit_last_words", "label"),
    [
        ("Genesis 1:1", 0, 0, "Genesis 1:1"),
        ("Genesis 1:1", 1, 2, "Genesis 1:1 (words 2–8)"),
        ("Genesis 1:2", 2, 2, "Genesis 1:2 (words 3–23)"),
        ("Genesis 1:2", 0, 2, "Genesis 1:2 (words 1–23)"),
        ("Genesis 1:2", 2, 0, "Genesis 1:2 (words 3–25)"),
        ("Genesis 1:1–2", 0, 0, "Genesis 1:1–2"),
        ("Genesis 1:1–2", 1, 1, "Genesis 1:1 word 2–2 word 24"),
        ("Genesis 1:2–3", 2, 1, "Genesis 1:2 word 3–3 word 9"),
        ("Genesis 1:2–3", 0, 1, "Genesis 1:2–3 word 9"),
        ("Genesis 1:2–3", 2, 0, "Genesis 1:2 word 3–3"),
        ("Revelation 22:21", 0, 0, "Revelation 22:21"),
        ("Titus 1:16–2:1", 0, 0, "Titus 1:16–2:1"),
        ("Genesis 2:25–10:1", 0, 0, "Genesis 2:25–10:1"),
        ("Titus 3:15–Philemon 1:1", 0, 0, "Titus 3:15–Philemon 1:1"),
    ],
)
def test_describe_a_song_passage_with_verse_and_word_anchors(
    reference: str, skip_first_words: int, omit_last_words: int, label: str
) -> None:
    scripture = WorldEnglishBible()
    edition_id = WORLD_ENGLISH_BIBLE_EDITION_ID
    _, source = scripture.resolve(edition_id, reference)
    song_passage = ScriptureRange(
        edition_id, source.start + skip_first_words, source.stop - omit_last_words
    )

    assert scripture.reference_for(edition_id, song_passage) == label


@pytest.mark.parametrize(
    ("edition_id", "passage"),
    [
        ("unknown", ScriptureRange("unknown", 0, 10)),
        (WORLD_ENGLISH_BIBLE_EDITION_ID, ScriptureRange("other-edition", 0, 10)),
        (
            WORLD_ENGLISH_BIBLE_EDITION_ID,
            ScriptureRange(WORLD_ENGLISH_BIBLE_EDITION_ID, 0, 2_000_000),
        ),
    ],
)
def test_do_not_label_words_outside_the_known_edition(
    edition_id: str, passage: ScriptureRange
) -> None:
    with pytest.raises(KeyError):
        WorldEnglishBible().reference_for(edition_id, passage)
