from dataclasses import replace
from unittest.mock import create_autospec

import pytest

from bible_music.app.take_review.errors import TakeReviewInputNotFound
from bible_music.app.take_review.get_audio_revision import GetAudioRevision
from bible_music.app.take_review.get_take import GetTake
from bible_music.app.take_review.ports.outbound import (
    AudioRevisionLookup,
    TakeLookup,
    TakeReviewLookup,
)
from bible_music.app.take_review.queries import GetAudioRevisionQuery, GetTakeQuery
from bible_music.app.take_review.views import PlacementOriginView
from bible_music.domain.arrangement import ScriptureEcho
from bible_music.domain.generation_request import GenerationRequest, GeneratorIdentity
from bible_music.domain.take import AudioRevisionRef
from bible_music.domain.take_review import ListenerObservation
from tests.fixtures.arrangements import with_placements

pytestmark = [pytest.mark.unit, pytest.mark.q2]


def test_open_returns_the_exact_registered_take_with_an_arrangement(
    registered_take: tuple[TakeReviewLookup, ListenerObservation],
) -> None:
    take_lookup, observation = registered_take
    take, arrangement = take_lookup.load(observation.audio_revision)
    lookup = create_autospec(TakeLookup, instance=True)
    lookup.generation_for_take.return_value = None
    lookup.find_take_with_arrangement.return_value = (take, arrangement)

    opened = GetTake(lookup)(GetTakeQuery("registered-take"))

    lookup.find_take_with_arrangement.assert_called_once_with("registered-take")
    assert opened.generation is None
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


def test_opening_a_take_opens_the_original_even_after_a_repair(
    registered_take: tuple[TakeReviewLookup, ListenerObservation],
) -> None:
    lookup, observation = registered_take
    take, arrangement = lookup.load(observation.audio_revision)
    repaired = take.record_repair(take.original_audio.ref, "f" * 64, 3000, (800,))
    catalog = create_autospec(TakeLookup, instance=True)
    catalog.generation_for_take.return_value = None
    catalog.find_take_with_arrangement.return_value = (repaired, arrangement)

    assert (
        GetTake(catalog)(GetTakeQuery("registered-take")).audio_revision == "original"
    )


def test_opening_an_exact_revision_selects_the_registered_repair(
    registered_take: tuple[TakeReviewLookup, ListenerObservation],
) -> None:
    lookup, observation = registered_take
    take, arrangement = lookup.load(observation.audio_revision)
    repaired = take.record_repair(take.original_audio.ref, "f" * 64, 3000, (800,))
    repair = repaired.revisions[-1].ref
    exact_lookup = create_autospec(AudioRevisionLookup, instance=True)
    exact_lookup.load.return_value = (repaired, arrangement)
    request = GenerationRequest(
        arrangement.revision,
        GeneratorIdentity("local", "Studio"),
        "We sing",
        arrangement.treatment.prompt,
        "Choir",
    )
    exact_lookup.generation_for_take.return_value = ("album", "request", request)

    selected = GetAudioRevision(exact_lookup)(GetAudioRevisionQuery(repair))

    exact_lookup.generation_for_take.assert_called_once_with("registered-take")
    assert selected.generation is not None
    assert selected.generation.sent_prompt == "Repeat the chorus in harmony."
    assert selected.audio_revision == repair.revision
    assert selected.audio_revisions[-1].join_cues_ms == (800,)


def test_opening_an_unknown_revision_reports_the_exact_recording() -> None:
    exact_lookup = create_autospec(AudioRevisionLookup, instance=True)
    exact_lookup.load.side_effect = KeyError("unknown")

    with pytest.raises(
        TakeReviewInputNotFound,
        match="Audio revision 'unknown' was not found for take 'registered-take'",
    ):
        GetAudioRevision(exact_lookup)(
            GetAudioRevisionQuery(AudioRevisionRef("registered-take", "unknown"))
        )


def test_open_displays_the_arranged_echo_and_overlap(
    registered_take: tuple[TakeReviewLookup, ListenerObservation],
) -> None:
    take_lookup, observation = registered_take
    take, arrangement = take_lookup.load(observation.audio_revision)
    lead, chorus, final = arrangement.placements
    echo = replace(final, voice="backing", origin=ScriptureEcho(1), overlaps_with=1)
    lookup = create_autospec(TakeLookup, instance=True)
    lookup.generation_for_take.return_value = None
    lookup.find_take_with_arrangement.return_value = (
        take,
        with_placements(arrangement, lead, chorus, echo, final),
    )

    opened = GetTake(lookup)(GetTakeQuery("registered-take"))

    backing = opened.arrangement.placements[2]
    assert backing.origin is PlacementOriginView.ECHO
    assert (backing.voice, backing.words, backing.echo_of, backing.overlaps_with) == (
        "backing",
        ("give", "thanks"),
        1,
        1,
    )
