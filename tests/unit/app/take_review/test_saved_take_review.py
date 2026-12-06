from dataclasses import replace
from unittest.mock import create_autospec

import pytest

from bible_music.app.take_review.commands import SaveTakeReviewCommand
from bible_music.app.take_review.ports.outbound import TakeReviewLookup, TakeReviewStore
from bible_music.app.take_review.queries import AssessTakeQuery
from bible_music.app.take_review.review_take import ReviewTake
from bible_music.app.take_review.save_take_review import (
    SaveTakeReview,
    TakeReviewConflict,
)
from bible_music.app.take_review.views import (
    AuditionWindowView,
    FindingView,
    ReviewOutcomeView,
    TimingPrecisionView,
)
from bible_music.domain.arrangement import ArrangementRevision
from bible_music.domain.take_review import ReviewOutcome, TakeReview

pytestmark = [pytest.mark.unit, pytest.mark.q2]


class InMemoryReviewStore:
    def __init__(self) -> None:
        self._reviews: dict[str, TakeReview] = {}

    def find(self, review_id: str) -> TakeReview | None:
        return self._reviews.get(review_id)

    def save_if_absent(self, review: TakeReview) -> TakeReview:
        return self._reviews.setdefault(review.review_id, review)


def command_for(
    lookup: TakeReviewLookup, query: AssessTakeQuery
) -> SaveTakeReviewCommand:
    assessment = ReviewTake(lookup)(query)
    return SaveTakeReviewCommand(
        query.review_id,
        query.audio_revision,
        query.observation,
        arrangement_revision=ArrangementRevision(
            assessment.arrangement_id, assessment.arrangement_revision
        ),
        arrangement_digest=assessment.arrangement_digest,
    )


def test_a_producer_can_save_an_assessment_with_an_inferred_audition_window(
    replayed_take: tuple[TakeReviewLookup, AssessTakeQuery],
) -> None:
    lookup, assessment = replayed_take
    store = InMemoryReviewStore()

    saved = SaveTakeReview(lookup, store)(command_for(lookup, assessment))
    recorded = store.find(assessment.review_id)

    assert recorded is not None
    assert recorded.observation == assessment.observation
    assert saved.review_id == recorded.review_id == assessment.review_id
    assert saved.findings == (
        FindingView(
            "with", 12, 0, AuditionWindowView(220, 1100, TimingPrecisionView.INFERRED)
        ),
    )


def test_retry_with_matching_evidence_returns_the_stored_review(
    replayed_take: tuple[TakeReviewLookup, AssessTakeQuery],
) -> None:
    lookup, assessment = replayed_take
    command = command_for(lookup, assessment)
    store = InMemoryReviewStore()
    saved = SaveTakeReview(lookup, store)(command)
    unavailable = create_autospec(TakeReviewLookup, instance=True, spec_set=True)
    unavailable.load.side_effect = KeyError
    retry = SaveTakeReview(unavailable, store)

    assert retry(replace(command, observation=replace(command.observation))) == saved


def test_different_evidence_cannot_replace_a_saved_assessment(
    replayed_take: tuple[TakeReviewLookup, AssessTakeQuery],
) -> None:
    lookup, assessment = replayed_take
    command = command_for(lookup, assessment)
    store = InMemoryReviewStore()
    save = SaveTakeReview(lookup, store)
    save(command)
    recorded = store.find(command.review_id)
    different = replace(command.observation, listener="another listener")

    with pytest.raises(TakeReviewConflict, match="already records different evidence"):
        save(replace(command, observation=different))

    assert recorded is not None
    assert store.find(command.review_id) == recorded


def test_reusing_a_review_id_for_a_new_arrangement_revision_reports_a_conflict(
    replayed_take: tuple[TakeReviewLookup, AssessTakeQuery],
) -> None:
    lookup, assessment = replayed_take
    command = command_for(lookup, assessment)
    store = InMemoryReviewStore()
    save = SaveTakeReview(lookup, store)
    save(command)

    revised = replace(
        command, arrangement_revision=ArrangementRevision("arrangement", "2")
    )
    with pytest.raises(
        TakeReviewConflict, match="already records a different arrangement revision"
    ):
        save(revised)

    recorded = store.find(command.review_id)
    assert recorded is not None
    assert recorded.arrangement_revision == ArrangementRevision("arrangement", "1")


def test_a_matching_competing_write_returns_the_original_assessment(
    replayed_take: tuple[TakeReviewLookup, AssessTakeQuery],
) -> None:
    lookup, assessment = replayed_take
    command = command_for(lookup, assessment)
    winner = TakeReview(
        command.review_id,
        command.arrangement_revision,
        command.observation,
        ReviewOutcome.INCONCLUSIVE,
        (),
        command.arrangement_digest,
    )
    contention = create_autospec(TakeReviewStore, instance=True, spec_set=True)
    contention.find.return_value = None
    contention.save_if_absent.return_value = winner

    saved = SaveTakeReview(lookup, contention)(command)

    assert saved.outcome is ReviewOutcomeView.INCONCLUSIVE
    assert saved.findings == ()


def test_a_competing_write_reports_a_conflict_through_the_application(
    replayed_take: tuple[TakeReviewLookup, AssessTakeQuery],
) -> None:
    lookup, assessment = replayed_take
    command = command_for(lookup, assessment)
    store = InMemoryReviewStore()
    different = replace(command.observation, listener="the other listener")
    SaveTakeReview(lookup, store)(replace(command, observation=different))
    contention = create_autospec(TakeReviewStore, instance=True, spec_set=True)
    contention.find.return_value = None
    contention.save_if_absent.side_effect = store.save_if_absent
    save = SaveTakeReview(lookup, contention)

    with pytest.raises(TakeReviewConflict, match="already records different evidence"):
        save(command)


def test_a_competing_write_with_a_different_arrangement_reports_a_conflict(
    replayed_take: tuple[TakeReviewLookup, AssessTakeQuery],
) -> None:
    lookup, assessment = replayed_take
    command = command_for(lookup, assessment)
    store = InMemoryReviewStore()
    SaveTakeReview(lookup, store)(command)
    record = store.find(command.review_id)
    assert record is not None
    winner = replace(
        record, arrangement_revision=ArrangementRevision("arrangement", "2")
    )
    contention = create_autospec(TakeReviewStore, instance=True, spec_set=True)
    contention.find.return_value = None
    contention.save_if_absent.return_value = winner

    with pytest.raises(
        TakeReviewConflict, match="already records a different arrangement revision"
    ):
        SaveTakeReview(lookup, contention)(command)


def test_mismatched_evidence_leaves_review_history_empty(
    replayed_take: tuple[TakeReviewLookup, AssessTakeQuery],
) -> None:
    lookup, assessment = replayed_take
    store = InMemoryReviewStore()
    command = command_for(lookup, assessment)
    save = SaveTakeReview(lookup, store)
    wrong_revision = replace(assessment.audio_revision, revision="another revision")
    with pytest.raises(ValueError, match="different audio revision"):
        save(replace(command, audio_revision=wrong_revision))

    assert store.find(assessment.review_id) is None


def test_first_save_checks_the_arrangement_revision_before_writing(
    replayed_take: tuple[TakeReviewLookup, AssessTakeQuery],
) -> None:
    lookup, assessment = replayed_take
    store = InMemoryReviewStore()
    save = SaveTakeReview(lookup, store)
    command = replace(
        command_for(lookup, assessment),
        arrangement_revision=ArrangementRevision("arrangement", "older"),
    )

    with pytest.raises(TakeReviewConflict, match="arrangement revision changed"):
        save(command)

    assert store.find(command.review_id) is None


@pytest.mark.parametrize("stale_digest", ["0" * 64, "f" * 64])
def test_first_save_rejects_arrangement_content_changed_since_assessment(
    replayed_take: tuple[TakeReviewLookup, AssessTakeQuery],
    stale_digest: str,
) -> None:
    lookup, assessment = replayed_take
    store = InMemoryReviewStore()
    command = replace(command_for(lookup, assessment), arrangement_digest=stale_digest)

    with pytest.raises(TakeReviewConflict, match="arrangement content changed"):
        SaveTakeReview(lookup, store)(command)

    assert store.find(command.review_id) is None


def test_a_legacy_review_requires_a_new_review_id_to_save_again(
    replayed_take: tuple[TakeReviewLookup, AssessTakeQuery],
) -> None:
    lookup, assessment = replayed_take
    command = command_for(lookup, assessment)
    store = InMemoryReviewStore()
    take, arrangement = lookup.load(command.audio_revision)
    legacy = replace(
        TakeReview.assess(command.review_id, take, arrangement, command.observation),
        arrangement_digest=None,
    )
    store.save_if_absent(legacy)

    with pytest.raises(
        TakeReviewConflict, match=r"could not be verified\. Use a new review ID"
    ):
        SaveTakeReview(lookup, store)(command)
