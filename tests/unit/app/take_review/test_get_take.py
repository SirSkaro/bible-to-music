from dataclasses import replace
from unittest.mock import create_autospec

import pytest

from bible_music.app.take_review.errors import TakeReviewInputNotFound
from bible_music.app.take_review.get_take import GetTake
from bible_music.app.take_review.ports.outbound import TakeLookup, TakeReviewLookup
from bible_music.app.take_review.queries import GetTakeQuery
from bible_music.domain.take_review import ListenerObservation

pytestmark = [pytest.mark.unit, pytest.mark.q2]


def test_open_returns_the_exact_registered_take_with_an_arrangement(
    registered_take: tuple[TakeReviewLookup, ListenerObservation],
) -> None:
    take_lookup, observation = registered_take
    take, arrangement = take_lookup.load(observation.audio_revision)
    lookup = create_autospec(TakeLookup, instance=True)
    lookup.find_take_with_arrangement.return_value = (take, arrangement)

    opened = GetTake(lookup)(GetTakeQuery("registered-take"))

    lookup.find_take_with_arrangement.assert_called_once_with("registered-take")
    assert opened.take_id == "registered-take"
    assert opened.audio_revision == "original"
    assert opened.arrangement_id == "arrangement"
    assert opened.arrangement_revision == "1"
    assert opened.arrangement.placements[0].words == ("we", "sing", "with", "joy")


def test_open_identifies_the_missing_take() -> None:
    lookup = create_autospec(TakeLookup, instance=True)
    lookup.find_take_with_arrangement.side_effect = KeyError("unknown")

    with pytest.raises(TakeReviewInputNotFound, match="Take 'unknown' was not found"):
        GetTake(lookup)(GetTakeQuery("unknown"))


def test_open_displays_the_arranged_echo_and_overlap(
    registered_take: tuple[TakeReviewLookup, ListenerObservation],
) -> None:
    take_lookup, observation = registered_take
    take, arrangement = take_lookup.load(observation.audio_revision)
    lead, chorus, final = arrangement.placements
    echo = replace(final, voice="backing", echo_of=1, overlaps_with=1)
    lookup = create_autospec(TakeLookup, instance=True)
    lookup.find_take_with_arrangement.return_value = (
        take,
        replace(arrangement, placements=(lead, chorus, echo)),
    )

    opened = GetTake(lookup)(GetTakeQuery("registered-take"))

    backing = opened.arrangement.placements[2]
    assert (backing.voice, backing.words, backing.echo_of, backing.overlaps_with) == (
        "backing",
        ("give", "thanks"),
        1,
        1,
    )
