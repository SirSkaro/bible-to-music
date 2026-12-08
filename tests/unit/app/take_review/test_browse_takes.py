from unittest.mock import create_autospec

import pytest

from bible_music.app.take_review.browse_takes import BrowseTakes
from bible_music.app.take_review.ports.outbound import RegisteredTakeCatalog
from bible_music.app.take_review.queries import BrowseTakesQuery
from bible_music.app.take_review.views import BrowseTakesView, SongPassageTakesView
from bible_music.domain.arrangement import ArrangementRevision
from bible_music.domain.scripture import (
    PassagePlanRevision,
    ScriptureRange,
    SongPassage,
)
from bible_music.domain.take import AudioRevisionRef, Take

pytestmark = [pytest.mark.unit, pytest.mark.q2]


def test_takes_with_different_arrangements_share_a_song_passage_group() -> None:
    scripture = ScriptureRange("synthetic", 10, 16)
    passage = SongPassage(PassagePlanRevision("plan", "1"), scripture)
    later_passage = SongPassage(PassagePlanRevision("plan", "2"), scripture)
    repeated = Take(
        ArrangementRevision("repeated", "2"), AudioRevisionRef("first", "revision-a")
    )
    terminal = Take(
        ArrangementRevision("terminal", "1"), AudioRevisionRef("second", "revision-b")
    )
    later_take = Take(
        ArrangementRevision("repeated", "3"), AudioRevisionRef("third", "revision-c")
    )
    catalog = create_autospec(RegisteredTakeCatalog, instance=True)
    catalog.list_registered_takes.return_value = (
        (passage, repeated),
        (later_passage, later_take),
        (passage, terminal),
    )

    result = BrowseTakes(catalog)(BrowseTakesQuery())

    assert result == BrowseTakesView(
        (
            SongPassageTakesView("plan", "1", "synthetic", 10, 16, ("first", "second")),
            SongPassageTakesView("plan", "2", "synthetic", 10, 16, ("third",)),
        )
    )


def test_an_empty_catalog_has_no_song_passages() -> None:
    catalog = create_autospec(RegisteredTakeCatalog, instance=True)
    catalog.list_registered_takes.return_value = ()

    assert BrowseTakes(catalog)(BrowseTakesQuery()) == BrowseTakesView(())
