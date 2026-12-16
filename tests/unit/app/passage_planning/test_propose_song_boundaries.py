from dataclasses import replace
from unittest.mock import Mock

import pytest

from bible_music.app.passage_planning.errors import (
    BoundaryArtistUnavailable,
    InvalidScripturePaste,
    PassageNotFound,
)
from bible_music.app.passage_planning.ports.inbound import ProposeSongBoundariesPort
from bible_music.app.passage_planning.ports.outbound import SongBoundaryArtist
from bible_music.app.passage_planning.preview_passage import ProposeSongBoundaries
from bible_music.app.passage_planning.queries import ProposeSongBoundariesQuery
from bible_music.domain.passage_plan import PermittedEnding, SongBoundaryPolicy
from bible_music.domain.scripture_parsing import GreedyScriptureParser
from tests.unit.app.passage_planning.example import WORKED_EXAMPLE, InMemoryScripture

pytestmark = [pytest.mark.unit, pytest.mark.q2]

REQUEST = ProposeSongBoundariesQuery(
    "Studio translation",
    "Example 1:1–4",
    WORKED_EXAMPLE,
    SongBoundaryPolicy(PermittedEnding.SENTENCE_OR_SEMICOLON),
    pins=frozenset({8}),
)


@pytest.fixture
def artist() -> Mock:
    return Mock(spec_set=SongBoundaryArtist)


@pytest.fixture
def propose(artist: Mock) -> ProposeSongBoundariesPort:
    return ProposeSongBoundaries(InMemoryScripture(), GreedyScriptureParser(), artist)


def test_artist_sees_the_whole_source_and_can_add_a_cut_after_a_pin(
    propose: ProposeSongBoundariesPort, artist: Mock
) -> None:
    artist.propose.return_value = frozenset({12})

    preview = propose(REQUEST)

    words, pins, choices = artist.propose.call_args.args
    assert " ".join(word.text for word in words) == (
        "At dawn the singers gathered beside the river; then the bells rang. "
        "The choir waited; everyone listened. Dr. Vale called, “Ready?”"
    )
    assert words[11].verse == "Example 1:3"
    assert pins == preview.pins == {8}
    assert choices == {12, 15, 17}
    assert preview.cuts == {12}
    assert [(song.start, song.stop) for song in preview.song_passages] == [
        (0, 8),
        (8, 12),
        (12, 21),
    ]


@pytest.mark.parametrize(
    ("require_verse_end", "legal"), [(False, [12, 17]), (True, [17])]
)
def test_conflicting_pin_stops_delegation_and_offers_only_permitted_cuts(
    propose: ProposeSongBoundariesPort,
    artist: Mock,
    require_verse_end: bool,
    legal: list[int],
) -> None:
    policy = SongBoundaryPolicy(PermittedEnding.SENTENCE, require_verse_end)

    preview = propose(replace(REQUEST, policy=policy))

    artist.propose.assert_not_called()
    (conflict,) = preview.conflicts
    assert preview.pins == {8}
    assert conflict.position == 8
    assert [cut.position for cut in conflict.legal_alternatives] == legal
    assert not preview.song_passages


def test_a_request_for_a_partial_verse_waits_for_the_selected_last_word(
    propose: ProposeSongBoundariesPort, artist: Mock
) -> None:
    preview = propose(replace(REQUEST, reference="Example 1:1–4a"))

    artist.propose.assert_not_called()
    assert preview.source_endpoint.needs_selection
    assert [end.position for end in preview.source_endpoint.choices] == [18, 19, 20]
    assert not preview.song_passages


def test_delegation_sees_only_the_selected_words_and_their_original_verse_endings(
    propose: ProposeSongBoundariesPort, artist: Mock
) -> None:
    artist.propose.return_value = frozenset({8})
    preview = propose(replace(REQUEST, pins=frozenset(), source_stop=12))

    words, pins, choices = artist.propose.call_args.args
    assert len(words) == 12
    assert words[-1].text == "rang."
    assert not words[-1].verse_end
    assert pins == set()
    assert choices == {8}
    assert preview.source.reference == "Example 1:1–3a"
    assert [song.stop for song in preview.song_passages] == [8, 12]


def test_no_open_boundary_needs_an_artist_decision(
    propose: ProposeSongBoundariesPort, artist: Mock
) -> None:
    pins = frozenset({8, 12, 15, 17})

    preview = propose(replace(REQUEST, pins=pins))

    artist.propose.assert_not_called()
    assert preview.pins == pins
    assert not preview.cuts
    assert [song.stop for song in preview.song_passages] == [8, 12, 15, 17, 21]


def test_a_request_failure_cannot_be_mistaken_for_a_successful_empty_proposal(
    propose: ProposeSongBoundariesPort, artist: Mock
) -> None:

    artist.propose.side_effect = BoundaryArtistUnavailable("Cannot propose cuts.")
    with pytest.raises(BoundaryArtistUnavailable, match="Cannot propose cuts"):
        propose(REQUEST)


def test_even_without_pins_an_illegal_source_endpoint_prevents_a_request(
    propose: ProposeSongBoundariesPort, artist: Mock
) -> None:
    preview = propose(
        replace(
            REQUEST,
            pins=frozenset(),
            source_stop=12,
            policy=SongBoundaryPolicy(PermittedEnding.SENTENCE, require_verse_end=True),
        )
    )

    artist.propose.assert_not_called()
    (conflict,) = preview.conflicts
    assert conflict.kind == "source_end"
    assert conflict.position == 12
    assert [choice.position for choice in preview.source_endpoint.choices] == [
        12,
        17,
        21,
    ]
    assert not preview.song_passages


@pytest.mark.parametrize(
    ("reference", "error"),
    [("Titus 4", PassageNotFound), ("Example 1:1", InvalidScripturePaste)],
)
def test_invalid_sources_never_reach_the_artist(
    propose: ProposeSongBoundariesPort,
    artist: Mock,
    reference: str,
    error: type[Exception],
) -> None:
    with pytest.raises(error):
        propose(replace(REQUEST, reference=reference, text="2 Listen."))
    artist.propose.assert_not_called()


def test_an_illegal_artist_position_is_reported_alongside_the_other_cuts(
    propose: ProposeSongBoundariesPort, artist: Mock
) -> None:
    artist.propose.return_value = frozenset({12, 18, 22})

    preview = propose(REQUEST)

    assert preview.cuts == {12, 18, 22}
    assert preview.pins == {8}
    assert not preview.song_passages
    abbreviation, missing = preview.conflicts
    assert abbreviation.kind == missing.kind == "proposed_cut"
    assert abbreviation.position == 18
    assert abbreviation.boundary.before.text == "Dr."
    assert abbreviation.boundary.after.text == "Vale"
    assert missing.position == 22 and missing.boundary is None
    for conflict in preview.conflicts:
        assert [choice.position for choice in conflict.legal_alternatives] == [
            8,
            12,
            15,
            17,
        ]


def test_empty_proposal_leaves_one_song_when_the_producer_delegates_every_cut(
    propose: ProposeSongBoundariesPort, artist: Mock
) -> None:
    artist.propose.return_value = frozenset()

    preview = propose(replace(REQUEST, pins=frozenset()))

    assert artist.propose.call_args.args[2] == {8, 12, 15, 17}
    assert preview.song_passages == (preview.source,)
    assert not preview.cuts


def test_a_repeated_pin_stays_pinned_and_splits_the_source_only_once(
    propose: ProposeSongBoundariesPort, artist: Mock
) -> None:
    artist.propose.return_value = frozenset({8, 12})

    preview = propose(REQUEST)

    assert preview.pins == {8}
    assert preview.cuts == {12}
    assert [song.stop for song in preview.song_passages] == [8, 12, 21]
