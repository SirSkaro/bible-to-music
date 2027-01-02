from dataclasses import dataclass
from enum import Enum
from typing import ClassVar

from .take_review import Finding, ReviewOutcome, TakeReview


class Judgment(Enum):
    AGREES = "agrees"
    DIFFERS = "differs"
    INCONCLUSIVE = "inconclusive"
    UNASSESSED = "unassessed"


@dataclass(frozen=True)
class CriterionAssessment:
    criterion: str
    judgment: Judgment
    reason: str


@dataclass(frozen=True)
class ScreenedFinding:
    finding: Finding

    @property
    def investigation(self) -> str:
        if self.finding.unresolved:
            if len(self.finding.voices) > 1:
                return "Listen for each part. Which voice carries the words?"
            return "Listen in context. Where do the reported words belong?"
        if not self.finding.expected_words:
            return "Do the extra words reinforce the text or compete with it?"
        if self.finding.observed_word_indexes:
            return "Which wording would a learner repeat?"
        return "Check whether the singer or the listener skipped the words."


@dataclass(frozen=True)
class BlindScreening:
    """Apply the built-in rubric to one immutable blind review.

    Screening preserves evidence. Forgetting the investigation on each
    screened finding recovers the original findings in order, even when
    uncertainty in one region makes the whole comparison inconclusive.
    """

    review: TakeReview
    rubric_name: ClassVar[str] = "Built-in screening"
    rubric_revision: ClassVar[str] = "1"

    @property
    def findings(self) -> tuple[ScreenedFinding, ...]:
        return tuple(ScreenedFinding(finding) for finding in self.review.findings)

    @property
    def assessments(self) -> tuple[CriterionAssessment, ...]:
        return (
            _transcript(self.review),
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


def _transcript(review: TakeReview) -> CriterionAssessment:
    match review.outcome:
        case ReviewOutcome.MATCH:
            return CriterionAssessment(
                "Transcript",
                Judgment.AGREES,
                "The reported words match the arrangement.",
            )
        case ReviewOutcome.OMISSION:
            return CriterionAssessment(
                "Transcript", Judgment.DIFFERS, "The listener left out arranged words."
            )
        case ReviewOutcome.LYRIC_DIFFERENCES:
            return CriterionAssessment(
                "Transcript",
                Judgment.DIFFERS,
                "The listener reported different or additional words.",
            )
        case ReviewOutcome.INCONCLUSIVE:
            return CriterionAssessment(
                "Transcript",
                Judgment.INCONCLUSIVE,
                "Some words could fit more than one place or part."
                if review.findings
                else "No reliable word match locates a difference. Check the whole recording.",
            )
