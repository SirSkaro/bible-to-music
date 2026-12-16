import pytest

from bible_music.app.passage_planning.ports.outbound import SongBoundaryArtist
from bible_music.artist_adapter.boundaries import OfflineBoundaryArtist
from bible_music.domain.scripture import ScriptureWord, WordEnding

pytestmark = [pytest.mark.unit, pytest.mark.q2]


def _sentence(length: int) -> tuple[ScriptureWord, ...]:
    return (ScriptureWord("sing", "1:1"),) * (length - 1) + (
        ScriptureWord("together.", "1:1", WordEnding.SENTENCE),
    )


@pytest.mark.parametrize(("length", "expected"), [(100, set()), (101, {50})])
def test_a_long_passage_can_split_at_a_sentence_while_a_shorter_one_stays_together(
    length: int, expected: set[int]
) -> None:
    artist: SongBoundaryArtist = OfflineBoundaryArtist()
    words = _sentence(50) + _sentence(length - 50)
    assert artist.propose(words, frozenset(), frozenset({50})) == expected


@pytest.mark.parametrize(
    ("choices", "expected"),
    [
        ({29, 91}, set()),
        ({30, 91}, {30}),
        ({29, 90}, {90}),
        ({50, 60, 89}, {89}),
        ({50, 60}, {50}),
        ({40, 55, 70}, {55}),
        ({45, 75}, {45}),
    ],
)
def test_avoid_fragments_then_favor_sentence_semicolon_and_finally_balance(
    choices: set[int], expected: set[int]
) -> None:
    words = list(_sentence(120))
    words[49] = ScriptureWord("wait;", "1:1", WordEnding.SEMICOLON)
    words[88] = ScriptureWord("listen.", "1:1", WordEnding.SENTENCE)
    assert (
        OfflineBoundaryArtist().propose(tuple(words), frozenset(), frozenset(choices))
        == expected
    )


def test_fragment_size_and_balance_are_measured_from_the_preceding_pin() -> None:
    words = _sentence(30) + _sentence(20) + _sentence(100)
    artist = OfflineBoundaryArtist()
    # The next sentence is only 20 words. Cut midway through the remaining 120.
    assert artist.propose(words, frozenset({30}), frozenset({50, 60, 80, 90, 120})) == {
        90
    }


def test_artist_can_cut_before_between_and_after_pins() -> None:
    words = _sentence(60) * 8
    artist = OfflineBoundaryArtist()
    choices = frozenset({60, 180, 300, 420})
    assert artist.propose(words, frozenset({120, 360}), choices) == choices


def test_a_pin_can_leave_two_short_passages_with_no_reason_to_split_either() -> None:
    words = _sentence(50) * 4
    assert not OfflineBoundaryArtist().propose(
        words, frozenset({100}), frozenset({50, 150})
    )
