from hashlib import sha256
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
from bible_music.domain.take import AudioRevision, AudioRevisionRef, Take

pytestmark = [pytest.mark.unit, pytest.mark.q2]


def test_takes_with_different_arrangements_share_a_song_passage_group() -> None:
    scripture = ScriptureRange("synthetic", 10, 16)
    passage = SongPassage(PassagePlanRevision("plan", "1"), scripture)
    later_passage = SongPassage(PassagePlanRevision("plan", "2"), scripture)
    digest = sha256(b"WAV").hexdigest()
    repeated = Take(
        ArrangementRevision("repeated", "2"),
        AudioRevision(AudioRevisionRef("first", "revision-a"), digest),
    )
    terminal = Take(
        ArrangementRevision("terminal", "1"),
        AudioRevision(AudioRevisionRef("second", "revision-b"), digest),
    )
    later_take = Take(
        ArrangementRevision("repeated", "3"),
        AudioRevision(AudioRevisionRef("third", "revision-c"), digest),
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


def test_opening_a_song_passage_lists_only_takes_from_its_exact_plan_revision() -> None:
    scripture = ScriptureRange("synthetic", 10, 16)
    passage = SongPassage(PassagePlanRevision("plan", "2"), scripture)
    digest = sha256(b"WAV").hexdigest()
    catalog = create_autospec(RegisteredTakeCatalog, instance=True)
    catalog.list_registered_takes.return_value = tuple(
        (
            song_passage,
            Take(
                ArrangementRevision(take_id, "1"),
                AudioRevision(AudioRevisionRef(take_id, "original"), digest),
            ),
        )
        for song_passage, take_id in (
            (passage, "second-plan-revision"),
            (SongPassage(PassagePlanRevision("plan", "1"), scripture), "older-take"),
            (SongPassage(PassagePlanRevision("other", "2"), scripture), "other-plan"),
            (
                SongPassage(passage.plan_revision, ScriptureRange("synthetic", 16, 21)),
                "other-song-passage",
            ),
            (
                SongPassage(
                    passage.plan_revision, ScriptureRange("other-edition", 10, 16)
                ),
                "other-edition",
            ),
        )
    )

    requested = SongPassage(
        PassagePlanRevision("plan", "2"), ScriptureRange("synthetic", 10, 16)
    )
    result = BrowseTakes(catalog)(BrowseTakesQuery(song_passage=requested))

    assert result == BrowseTakesView(
        (
            SongPassageTakesView(
                "plan", "2", "synthetic", 10, 16, ("second-plan-revision",)
            ),
        )
    )


def test_existing_takes_includes_only_takes_outside_saved_song_passages() -> None:
    scripture = ScriptureRange("synthetic", 10, 16)
    saved = SongPassage(PassagePlanRevision("plan", "2"), scripture)
    earlier = SongPassage(PassagePlanRevision("plan", "1"), scripture)
    digest = sha256(b"WAV").hexdigest()
    catalog = create_autospec(RegisteredTakeCatalog, instance=True)
    catalog.list_registered_takes.return_value = (
        (
            saved,
            Take(
                ArrangementRevision("saved", "1"),
                AudioRevision(AudioRevisionRef("saved-take", "original"), digest),
            ),
        ),
        (
            earlier,
            Take(
                ArrangementRevision("earlier", "1"),
                AudioRevision(AudioRevisionRef("earlier-take", "original"), digest),
            ),
        ),
    )

    result = BrowseTakes(catalog)(
        BrowseTakesQuery(exclude_song_passages=frozenset({saved}))
    )

    assert result == BrowseTakesView(
        (SongPassageTakesView("plan", "1", "synthetic", 10, 16, ("earlier-take",)),)
    )
