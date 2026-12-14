from unittest.mock import create_autospec

import pytest

from bible_music.app.take_review.browse_takes import (
    BrowseExistingTakes,
    BrowseSongPassageTakes,
)
from bible_music.app.take_review.ports.outbound import (
    RegisteredTakeCatalog,
    SongPassageTakeCatalog,
)
from bible_music.app.take_review.queries import (
    BrowseExistingTakesQuery,
    BrowseSongPassageTakesQuery,
)
from bible_music.app.take_review.views import (
    BrowseTakesView,
    SongPassageTakesView,
    SongPassageView,
)
from bible_music.domain.scripture import (
    PassagePlanRevision,
    ScriptureRange,
    SongPassage,
)

pytestmark = [pytest.mark.unit, pytest.mark.q2]

SCRIPTURE = ScriptureRange("synthetic", 10, 16)
EARLIER = SongPassage(PassagePlanRevision("plan", "1"), SCRIPTURE)
LATER = SongPassage(PassagePlanRevision("plan", "2"), SCRIPTURE)


def test_existing_takes_groups_registrations_by_exact_song_passage() -> None:
    catalog = create_autospec(RegisteredTakeCatalog, instance=True)
    catalog.list_registered_takes.return_value = (
        (EARLIER, "first"),
        (LATER, "third"),
        (EARLIER, "second"),
    )

    result = BrowseExistingTakes(catalog)(BrowseExistingTakesQuery(frozenset()))

    assert result == BrowseTakesView(
        (
            SongPassageTakesView(
                SongPassageView("plan", "1", "synthetic", 10, 16), ("first", "second")
            ),
            SongPassageTakesView(
                SongPassageView("plan", "2", "synthetic", 10, 16), ("third",)
            ),
        )
    )


def test_an_empty_catalog_has_no_song_passages() -> None:
    catalog = create_autospec(RegisteredTakeCatalog, instance=True)
    catalog.list_registered_takes.return_value = ()

    assert BrowseExistingTakes(catalog)(
        BrowseExistingTakesQuery(frozenset())
    ) == BrowseTakesView(())


def test_browsing_a_saved_song_passage_reads_take_ids_for_that_exact_passage() -> None:
    catalog = create_autospec(SongPassageTakeCatalog, instance=True)
    catalog.list_take_ids_for_song_passage.side_effect = {
        LATER: ("second-plan-revision",)
    }.__getitem__

    result = BrowseSongPassageTakes(catalog)(BrowseSongPassageTakesQuery(LATER))

    assert result == BrowseTakesView(
        (
            SongPassageTakesView(
                SongPassageView("plan", "2", "synthetic", 10, 16),
                ("second-plan-revision",),
            ),
        )
    )


def test_existing_takes_includes_only_takes_outside_saved_song_passages() -> None:
    catalog = create_autospec(RegisteredTakeCatalog, instance=True)
    catalog.list_registered_takes.return_value = (
        (LATER, "saved-take"),
        (EARLIER, "earlier-take"),
    )

    result = BrowseExistingTakes(catalog)(BrowseExistingTakesQuery(frozenset({LATER})))

    assert result == BrowseTakesView(
        (
            SongPassageTakesView(
                SongPassageView("plan", "1", "synthetic", 10, 16), ("earlier-take",)
            ),
        )
    )
