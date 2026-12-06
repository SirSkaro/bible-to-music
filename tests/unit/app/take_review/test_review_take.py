from dataclasses import replace

import pytest

from bible_music.app.take_review.ports.inbound import AssessTakePort
from bible_music.app.take_review.ports.outbound import TakeReviewLookup
from bible_music.app.take_review.queries import AssessTakeQuery
from bible_music.app.take_review.review_take import ReviewTake, TakeReviewInputNotFound
from bible_music.app.take_review.views import (
    AuditionWindowView,
    EvidenceSourceView,
    FindingView,
    ObservedWordView,
    ReviewOutcomeView,
    TakeReviewView,
    TimingPrecisionView,
)
from bible_music.domain.take import AudioRevisionRef
from bible_music.domain.take_review import EvidenceSource, ObservedWord, TimingPrecision

pytestmark = [pytest.mark.unit, pytest.mark.q2]


@pytest.fixture
def imported_take(
    replayed_take: tuple[TakeReviewLookup, AssessTakeQuery],
) -> tuple[AssessTakePort, AssessTakeQuery]:
    lookup, query = replayed_take
    return ReviewTake(lookup), query


def test_producer_reviews_an_imported_take_and_gets_a_window_for_the_missing_word(
    imported_take: tuple[AssessTakePort, AssessTakeQuery],
) -> None:
    review_take, query = imported_take
    review = review_take(query)

    assert review == TakeReviewView(
        review_id="offline-review",
        take_id="imported-take",
        audio_revision="original",
        arrangement_id="arrangement",
        arrangement_revision="1",
        listener="recorded listener",
        evidence_source=EvidenceSourceView.FULL_MIX,
        observed_words=(
            ObservedWordView("we", None, None, TimingPrecisionView.PRECISE),
            ObservedWordView("sing", 220, 560, TimingPrecisionView.PRECISE),
            ObservedWordView("joy", 790, 1100, TimingPrecisionView.PRECISE),
            ObservedWordView("give", None, None, TimingPrecisionView.PRECISE),
            ObservedWordView("thanks", None, None, TimingPrecisionView.PRECISE),
            ObservedWordView("give", None, None, TimingPrecisionView.PRECISE),
            ObservedWordView("thanks", None, None, TimingPrecisionView.PRECISE),
        ),
        outcome=ReviewOutcomeView.OMISSION,
        findings=(
            FindingView(
                "with",
                12,
                0,
                AuditionWindowView(220, 1100, TimingPrecisionView.INFERRED),
            ),
        ),
        arrangement_digest="c827a9726997fc993dab91824b2b9341c943dd36a54db377d2d3c397dbe999dc",
    )


def test_producer_cannot_review_the_take_with_evidence_from_another_revision(
    imported_take: tuple[AssessTakePort, AssessTakeQuery],
) -> None:
    review_take, query = imported_take
    observation = query.observation
    wrong_revision = replace(query.audio_revision, revision="repair")

    with pytest.raises(ValueError, match="different audio revision"):
        review_take(
            replace(
                query, observation=replace(observation, audio_revision=wrong_revision)
            )
        )


def test_producer_can_inspect_an_omission_without_a_phrase_window(
    imported_take: tuple[AssessTakePort, AssessTakeQuery],
) -> None:
    review_take, query = imported_take
    observation = query.observation
    blurred_word = replace(
        observation.words[1], timing=None, precision=TimingPrecision.APPROXIMATE
    )
    observation = replace(
        observation,
        source=EvidenceSource.ISOLATED_VOCAL,
        words=(observation.words[0], blurred_word, *observation.words[2:]),
    )

    review = review_take(replace(query, observation=observation))

    assert review.evidence_source is EvidenceSourceView.ISOLATED_VOCAL
    assert review.observed_words[1] == ObservedWordView(
        "sing", None, None, TimingPrecisionView.APPROXIMATE
    )
    assert review.findings == (FindingView("with", 12, 0, None),)


@pytest.mark.parametrize(
    ("middle_words", "outcome"),
    [
        ((ObservedWord("with"), ObservedWord("joy")), ReviewOutcomeView.MATCH),
        ((), ReviewOutcomeView.INCONCLUSIVE),
    ],
)
def test_producer_can_distinguish_a_match_from_an_inconclusive_review(
    imported_take: tuple[AssessTakePort, AssessTakeQuery],
    middle_words: tuple[ObservedWord, ...],
    outcome: ReviewOutcomeView,
) -> None:
    review_take, query = imported_take
    observation = query.observation
    observation = replace(
        observation,
        words=(*observation.words[:2], *middle_words, *observation.words[3:]),
    )

    review = review_take(replace(query, observation=observation))

    assert review.outcome is outcome
    assert review.findings == ()


def test_review_reports_a_requested_revision_that_is_unavailable(
    imported_take: tuple[AssessTakePort, AssessTakeQuery],
) -> None:
    review_take, query = imported_take
    unknown = AudioRevisionRef("imported-take", "unavailable")
    query = replace(
        query,
        audio_revision=unknown,
        observation=replace(query.observation, audio_revision=unknown),
    )

    with pytest.raises(TakeReviewInputNotFound, match="unavailable"):
        review_take(query)
