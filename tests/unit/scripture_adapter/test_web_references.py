import pytest

from bible_music.domain.scripture import ScriptureRange
from bible_music.scripture_adapter.web import (
    WORLD_ENGLISH_BIBLE_EDITION_ID,
    WorldEnglishBible,
)

pytestmark = [pytest.mark.unit, pytest.mark.q1]


def test_reject_an_edition_identifier_that_sorts_before_the_available_edition() -> None:
    with pytest.raises(KeyError):
        WorldEnglishBible().resolve("another-edition", "Genesis 1:1")


def test_refuse_to_label_a_song_passage_from_an_earlier_edition() -> None:
    with pytest.raises(KeyError):
        WorldEnglishBible().reference_for(
            WORLD_ENGLISH_BIBLE_EDITION_ID, ScriptureRange("another-edition", 0, 10)
        )


@pytest.mark.parametrize("reference", ["Exodus 40:38–Leviticus 1:1", "Genesis 10:1–2"])
def test_keep_the_book_when_it_changes_and_shorten_the_endpoint_within_one_chapter(
    reference: str,
) -> None:
    catalog = WorldEnglishBible()
    edition_id = WORLD_ENGLISH_BIBLE_EDITION_ID
    _, passage = catalog.resolve(edition_id, reference)

    assert catalog.reference_for(edition_id, passage) == reference
