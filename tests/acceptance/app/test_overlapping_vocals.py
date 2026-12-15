from typing import Protocol
from unittest.mock import create_autospec

import pytest

from bible_music.app.take_review.commands import ListenToTakeCommand
from bible_music.app.take_review.listen_to_take import ListenToTake
from bible_music.app.take_review.ports.outbound import (
    BlindListener,
    TakeReviewLookup,
    TakeReviewStore,
    VerifiedTakeAudio,
)
from bible_music.app.take_review.views import ReviewOutcomeView, TakeReviewView
from bible_music.domain.arrangement import (
    Arrangement,
    LyricPlacement,
    ScriptureEcho,
)
from bible_music.domain.scripture import (
    PassagePlanRevision,
    ScriptureRange,
    SongPassage,
)
from bible_music.domain.take import Take
from bible_music.domain.take_review import (
    ObservedWord,
    TakeReview,
    WordTiming,
)
from tests.fixtures.treatments import VERSE_ONLY

pytestmark = [pytest.mark.acceptance, pytest.mark.unit, pytest.mark.q2]


class VocalReviewScenario(Protocol):
    def review_performance(self, *observation: ObservedWord) -> TakeReviewView: ...


class RegisteredPerformance:
    def __init__(self, arrangement: Arrangement) -> None:
        self._arrangement = arrangement

    def review_performance(self, *observation: ObservedWord) -> TakeReviewView:
        take = Take.create(self._arrangement.revision, "synthetic-full-mix")
        lookup = create_autospec(TakeReviewLookup, instance=True)
        lookup.load.return_value = take, self._arrangement
        audio = create_autospec(VerifiedTakeAudio, instance=True)
        audio.read_audio.return_value = b"synthetic full mix"
        listener = create_autospec(BlindListener, instance=True)
        listener.listen.return_value = "Recorded listener", observation
        reviews = create_autospec(TakeReviewStore, instance=True)
        reviews.save_if_absent.side_effect = _saved
        review = ListenToTake(lookup, audio, listener, reviews)
        return review(ListenToTakeCommand(take.original_audio.ref))


def _saved(review: TakeReview) -> TakeReview:
    return review


OPENING = ScriptureRange("synthetic", 0, 2)
COMPLETE_LINE = ScriptureRange("synthetic", 0, 4)


def _registered_performance(
    lead: tuple[LyricPlacement, ...], *, overlap: int
) -> VocalReviewScenario:
    song = SongPassage(PassagePlanRevision("hope", "1"), COMPLETE_LINE)
    echo = LyricPlacement(
        "verse", "backing", OPENING, origin=ScriptureEcho(0), overlaps_with=overlap
    )
    arrangement = Arrangement.create(
        "1",
        song,
        ("hold", "fast", "to", "hope"),
        (*lead, echo),
        VERSE_ONLY,
    )
    return RegisteredPerformance(arrangement)


@pytest.fixture
def producer() -> VocalReviewScenario:
    return _registered_performance(
        (
            LyricPlacement("verse", "lead", OPENING),
            LyricPlacement("verse", "lead", ScriptureRange("synthetic", 2, 4)),
        ),
        overlap=1,
    )


@pytest.fixture
def producer_reviewing_an_echo_over_the_whole_line() -> VocalReviewScenario:
    return _registered_performance(
        (LyricPlacement("verse", "lead", COMPLETE_LINE),), overlap=0
    )


@pytest.fixture
def producer_reviewing_an_echo_over_the_last_word() -> VocalReviewScenario:
    return _registered_performance(
        (
            LyricPlacement("verse", "lead", ScriptureRange("synthetic", 0, 3)),
            LyricPlacement("verse", "lead", ScriptureRange("synthetic", 3, 4)),
        ),
        overlap=1,
    )


def _heard(text: str, start: int, stop: int) -> ObservedWord:
    return ObservedWord(text, WordTiming(start, stop))


def test_producer_accepts_an_arranged_echo_in_either_transcript_order(
    producer: VocalReviewScenario,
) -> None:
    opening = (_heard("hold", 300, 550), _heard("fast", 580, 900))
    to = _heard("to", 980, 1150)
    ending = (_heard("hope", 1180, 1550), _heard("fast", 1400, 1750))
    for heard in (
        (*opening, _heard("hold", 950, 1250), to, *ending),
        (*opening, to, _heard("hold", 1050, 1350), *ending),
    ):
        review = producer.review_performance(*heard)
        assert review.outcome is ReviewOutcomeView.MATCH
        assert review.findings == ()


def test_producer_sees_an_omission_when_the_backing_singer_echoes_the_missing_word(
    producer: VocalReviewScenario,
) -> None:
    review = producer.review_performance(
        _heard("hold", 3300, 3550),
        _heard("to", 3980, 4150),
        _heard("hold", 4050, 4350),
        _heard("hope", 4180, 4550),
        _heard("fast", 4400, 4750),
    )

    assert review.outcome is ReviewOutcomeView.OMISSION
    (finding,) = review.findings
    assert tuple(word.text for word in finding.expected_words) == ("fast",)
    assert finding.voices == ("lead",)
    assert not finding.unresolved
    assert finding.audition_window is not None
    assert (finding.audition_window.start_ms, finding.audition_window.end_ms) == (
        3300,
        4150,
    )


def test_producer_sees_uncertain_attribution_when_a_word_could_be_either_singer(
    producer_reviewing_an_echo_over_the_whole_line: VocalReviewScenario,
) -> None:
    review = producer_reviewing_an_echo_over_the_whole_line.review_performance(
        _heard("hold", 300, 550),
        _heard("fast", 580, 900),
        _heard("to", 980, 1150),
        _heard("hope", 1180, 1550),
    )

    assert review.outcome is ReviewOutcomeView.INCONCLUSIVE
    (finding,) = review.findings
    assert finding.unresolved
    assert set(finding.voices) == {"lead", "backing"}
    assert any(word.text == "fast" for word in finding.expected_words)
    assert any(word.text == "fast" for word in finding.observed_words)
    assert finding.audition_window is not None
    assert finding.audition_window.start_ms <= 580
    assert finding.audition_window.end_ms >= 900


def test_producer_sees_an_unheard_backing_echo_with_a_complete_lead(
    producer_reviewing_an_echo_over_the_last_word: VocalReviewScenario,
) -> None:
    review = producer_reviewing_an_echo_over_the_last_word.review_performance(
        _heard("hold", 300, 550),
        _heard("fast", 580, 900),
        _heard("to", 980, 1150),
        _heard("hope", 1180, 1550),
    )

    assert review.outcome is ReviewOutcomeView.OMISSION
    (finding,) = review.findings
    assert tuple(word.text for word in finding.expected_words) == ("hold", "fast")
    assert finding.voices == ("backing",)
    assert not finding.unresolved


def test_producer_auditions_an_unplanned_word_between_backing_words(
    producer: VocalReviewScenario,
) -> None:
    review = producer.review_performance(
        _heard("hold", 300, 550),
        _heard("fast", 580, 900),
        _heard("to", 980, 1150),
        _heard("hope", 1180, 1270),
        _heard("hold", 1200, 1350),
        _heard("now", 1360, 1450),
        _heard("fast", 1460, 1750),
    )

    assert review.outcome is ReviewOutcomeView.LYRIC_DIFFERENCES
    (finding,) = review.findings
    assert finding.expected_words == ()
    assert tuple(word.text for word in finding.observed_words) == ("now",)
    assert finding.voices == ("backing",)
    assert not finding.unresolved
    assert finding.audition_window is not None
    assert (finding.audition_window.start_ms, finding.audition_window.end_ms) == (
        1360,
        1450,
    )
