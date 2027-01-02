from dataclasses import FrozenInstanceError, replace

import pytest

from bible_music.domain.arrangement import LyricPlacement, ScriptureEcho
from bible_music.domain.blind_screening import (
    BlindScreening,
    CriterionAssessment,
    Judgment,
)
from bible_music.domain.take_review import ObservedWord
from tests.fixtures.arrangements import arrangement_with, with_placements
from tests.fixtures.take_reviews import assess_words

pytestmark = [pytest.mark.unit, pytest.mark.q2]


def test_agreement_establishes_only_what_the_listener_transcribed() -> None:
    review = assess_words(
        arrangement_with(("Remember", "these", "words")),
        tuple(map(ObservedWord, ("Remember", "these", "words"))),
    )

    screening = BlindScreening(review)

    assert screening.review == review
    assert (screening.rubric_name, screening.rubric_revision) == (
        "Built-in screening",
        "1",
    )
    assert screening.assessments == (
        CriterionAssessment(
            "Transcript", Judgment.AGREES, "The reported words match the arrangement."
        ),
        CriterionAssessment(
            "Memorization",
            Judgment.UNASSESSED,
            "A transcript cannot tell us what a learner will repeat.",
        ),
        CriterionAssessment(
            "Pronunciation",
            Judgment.UNASSESSED,
            "Spelling can hide a mispronounced syllable.",
        ),
        CriterionAssessment(
            "Musical quality",
            Judgment.UNASSESSED,
            "A transcript leaves out melody and delivery.",
        ),
    )


def test_a_screening_cannot_be_reassigned_to_another_report_or_rewritten() -> None:
    verse = arrangement_with(("we", "sing", "today"))
    screening = BlindScreening(
        assess_words(verse, (ObservedWord("we"), ObservedWord("today")))
    )
    other = assess_words(verse, tuple(map(ObservedWord, ("we", "sing", "today"))))
    transcript = screening.assessments[0]
    (concern,) = screening.findings

    with pytest.raises(FrozenInstanceError):
        screening.review = other
    with pytest.raises(FrozenInstanceError):
        transcript.judgment = Judgment.AGREES
    with pytest.raises(FrozenInstanceError):
        concern.finding = replace(concern.finding, voices=("backing",))


def test_a_reported_omission_leaves_the_performance_open_to_investigation() -> None:
    review = assess_words(
        arrangement_with(("Remember", "these", "words")),
        (ObservedWord("Remember"), ObservedWord("words")),
    )

    screening = BlindScreening(review)
    transcript, memorization, pronunciation, music = screening.assessments
    assert transcript == CriterionAssessment(
        "Transcript", Judgment.DIFFERS, "The listener left out arranged words."
    )
    assert memorization.judgment is Judgment.UNASSESSED
    assert pronunciation.judgment is Judgment.UNASSESSED
    assert music.judgment is Judgment.UNASSESSED
    (concern,) = screening.findings
    assert concern.finding == review.findings[0]
    assert (
        concern.investigation
        == "Check whether the singer or the listener skipped the words."
    )


def test_unattributed_echo_calls_for_checking_both_parts() -> None:
    verse = arrangement_with(("hold", "fast"))
    echo = LyricPlacement(
        "verse",
        "backing",
        verse.song_passage.scripture,
        origin=ScriptureEcho(0),
        overlaps_with=0,
    )
    arrangement = with_placements(verse, *verse.placements, echo)
    review = assess_words(arrangement, (ObservedWord("hold"), ObservedWord("fast")))

    screening = BlindScreening(review)

    assert screening.assessments[0] == CriterionAssessment(
        "Transcript",
        Judgment.INCONCLUSIVE,
        "Some words could fit more than one place or part.",
    )
    (concern,) = screening.findings
    assert concern.finding.voices == ("lead", "backing")
    assert (
        concern.investigation == "Listen for each part. Which voice carries the words?"
    )


def test_a_clear_substitution_remains_beside_an_unresolved_repeat() -> None:
    review = assess_words(
        arrangement_with(("we", "sing", "with", "joy", "joy", "today")),
        tuple(map(ObservedWord, ("we", "speak", "with", "joy", "today"))),
    )
    screening = BlindScreening(review)

    assert screening.assessments[0].judgment is Judgment.INCONCLUSIVE
    assert tuple(item.finding for item in screening.findings) == review.findings
    substitution, repeat = screening.findings
    assert substitution.investigation == "Which wording would a learner repeat?"
    assert (
        repeat.investigation == "Listen in context. Where do the reported words belong?"
    )


def test_an_extra_response_could_help_or_compete_with_the_arranged_words() -> None:
    review = assess_words(
        arrangement_with(("we", "sing")),
        tuple(map(ObservedWord, ("we", "sing", "amen"))),
    )
    screening = BlindScreening(review)

    assert screening.assessments[0] == CriterionAssessment(
        "Transcript",
        Judgment.DIFFERS,
        "The listener reported different or additional words.",
    )
    (response,) = screening.findings
    assert (
        response.investigation
        == "Do the extra words reinforce the text or compete with it?"
    )


def test_no_anchor_leaves_the_comparison_inconclusive_and_unlocated() -> None:
    review = assess_words(arrangement_with(("we", "sing")), ())
    screening = BlindScreening(review)

    assert screening.assessments[0] == CriterionAssessment(
        "Transcript",
        Judgment.INCONCLUSIVE,
        "No reliable word match locates a difference. Check the whole recording.",
    )
    assert screening.findings == ()


def test_uncertainty_within_one_voice_calls_for_locating_the_repeat() -> None:
    verse = arrangement_with(("we", "sing", "joy", "joy", "today"))
    source = verse.song_passage.scripture
    echo = LyricPlacement(
        "verse",
        "backing",
        replace(source, stop=source.start + 1),
        origin=ScriptureEcho(0),
        overlaps_with=0,
    )
    review = assess_words(
        with_placements(verse, *verse.placements, echo),
        tuple(map(ObservedWord, "we we sing joy today".split())),
    )

    (concern,) = BlindScreening(review).findings

    assert concern.finding.voices == ("lead",)
    assert (
        concern.investigation
        == "Listen in context. Where do the reported words belong?"
    )
