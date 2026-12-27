from dataclasses import FrozenInstanceError, replace
from datetime import UTC, datetime, timedelta, timezone

import pytest

from bible_music.domain.arrangement import Arrangement, LyricPlacement
from bible_music.domain.finalist_list import (
    FinalistEntry,
    FinalistList,
    KeeperSelection,
)
from bible_music.domain.production_deletion import (
    DeletionImpact,
    SongPassageCleanupImpact,
    SongPassageRetention,
)
from bible_music.domain.rubric_review import ProducerRubric, RubricReview
from bible_music.domain.scripture import (
    PassagePlanRevision,
    ScriptureRange,
    SongPassage,
)
from bible_music.domain.take import AudioRevisionRef, Take
from bible_music.domain.take_review import (
    EvidenceSource,
    ListenerObservation,
    TakeReview,
)
from tests.fixtures.treatments import TERMINAL_CHORUS

pytestmark = [pytest.mark.unit, pytest.mark.q2]

PASSAGE = SongPassage(PassagePlanRevision("plan", "1"), ScriptureRange("edition", 0, 1))
RUBRIC = ProducerRubric(
    "Scripture memory", "1", "Require clear lyrics. Prefer a singable chorus."
)
DATE = datetime(2026, 12, 11, tzinfo=UTC)


def arrangement_for(passage: SongPassage = PASSAGE) -> Arrangement:
    return Arrangement.create(
        "1",
        passage,
        ("sing",),
        (LyricPlacement("chorus", "lead", passage.scripture),),
        TERMINAL_CHORUS,
    )


def reviewed_take(
    score: int | None, passage: SongPassage = PASSAGE, rubric: ProducerRubric = RUBRIC
) -> RubricReview:
    arrangement = arrangement_for(passage)
    take = Take.create(arrangement.revision, "a" * 64)
    return RubricReview.create(
        take=take,
        arrangement=arrangement,
        audio_revision=take.original_audio.ref,
        rubric=rubric,
        eligible=score is not None,
        score=score,
        reason="I assessed the chorus against my rubric.",
        full_mix_heard=True,
    )


def reviewed_original_and_repair(
    original_score: int,
) -> tuple[RubricReview, RubricReview]:
    original = reviewed_take(original_score)
    repair = replace(
        original,
        review_id="repair-review",
        audio_revision=AudioRevisionRef(original.audio_revision.take_id, "repair"),
        score=96,
    )
    return original, repair


def test_each_larger_limit_preserves_the_prefix_of_distinct_finalists() -> None:
    original, repair = reviewed_original_and_repair(93)
    earlier = reviewed_take(96)
    later = reviewed_take(96)
    next_take = reviewed_take(87)
    disqualified = reviewed_take(None)
    reviews = (disqualified, earlier, original, repair, later, next_take)

    full = FinalistList.create(PASSAGE, RUBRIC, reviews, len(reviews))
    assert tuple(entry.audio_revision for entry in full.finalists) == (
        earlier.audio_revision,
        repair.audio_revision,
        later.audio_revision,
        next_take.audio_revision,
    )
    for count in range(1, len(reviews)):
        shorter = FinalistList.create(PASSAGE, RUBRIC, reviews, count)
        assert shorter.finalists == full.finalists[:count]
    assert FinalistList.create(PASSAGE, RUBRIC, reviews).finalists == full.finalists[:3]


def test_tied_revisions_of_one_take_keep_the_first_supplied_review() -> None:
    original, repair = reviewed_original_and_repair(96)
    forward = FinalistList.create(PASSAGE, RUBRIC, (original, repair), 1)
    reverse = FinalistList.create(PASSAGE, RUBRIC, (repair, original), 1)
    assert forward.finalists[0].audio_revision == original.audio_revision
    assert reverse.finalists[0].audio_revision == repair.audio_revision


def test_the_keeper_preserves_the_exact_review_of_the_winning_repair() -> None:
    original, repair = reviewed_original_and_repair(74)
    reviews = (reviewed_take(98), original, repair)
    finalists = FinalistList.create(replace(PASSAGE), replace(RUBRIC), reviews)
    chosen = finalists.choose_keeper(replace(repair.audio_revision))

    assert finalists.finalists[1] == FinalistEntry(
        repair.review_id,
        PASSAGE,
        repair.audio_revision,
        RUBRIC,
        96,
        "I assessed the chorus against my rubric.",
    )
    assert chosen == KeeperSelection(finalists, finalists.finalists[1])


def test_no_eligible_reviews_leaves_the_shortlist_empty() -> None:
    assert FinalistList.create(PASSAGE, RUBRIC, (reviewed_take(None),)).finalists == ()


@pytest.mark.parametrize("count", [-1, 0])
def test_a_comparison_needs_a_positive_requested_count(count: int) -> None:
    with pytest.raises(ValueError, match="at least one"):
        FinalistList.create(PASSAGE, RUBRIC, (), count)


def test_cleanup_retains_takes_from_the_saved_choice() -> None:
    highest = reviewed_take(93)
    chosen = reviewed_take(80)
    shortlist = FinalistList.create(PASSAGE, RUBRIC, (chosen, highest))
    saved = shortlist.choose_keeper(chosen.audio_revision)

    assert SongPassageRetention.KEEPER_TAKE.retained_take_ids(saved) == (
        chosen.audio_revision.take_id,
    )
    assert SongPassageRetention.SAVED_FINALIST_TAKES.retained_take_ids(saved) == (
        highest.audio_revision.take_id,
        chosen.audio_revision.take_id,
    )


def test_a_keeper_only_selection_preserves_the_exact_chosen_entry() -> None:
    top = reviewed_take(94)
    original = reviewed_take(80)
    repair = replace(
        original,
        audio_revision=AudioRevisionRef(original.audio_revision.take_id, "repair"),
    )
    shortlist = FinalistList.create(PASSAGE, RUBRIC, (top, repair))
    saved = shortlist.choose_keeper(repair.audio_revision)

    retained = FinalistList.create_keeper_only_selection(saved)

    assert retained.shortlist.list_id != saved.shortlist.list_id
    assert retained.shortlist.finalists == (saved.keeper,)
    assert retained.keeper == saved.keeper


def test_the_cleanup_impact_identifies_replacement_of_the_saved_shortlist() -> None:
    reviewed = reviewed_take(79)
    shortlist = FinalistList.create(PASSAGE, RUBRIC, (reviewed,))
    saved = shortlist.choose_keeper(reviewed.audio_revision)
    deletion = DeletionImpact((), (), (), (), (), (), ("an-older-shortlist",), 0)
    impact = SongPassageCleanupImpact(
        saved, (reviewed.audio_revision.take_id,), deletion
    )

    assert impact.replaces_saved_shortlist is False
    replaced = replace(deletion, finalist_list_ids=(shortlist.list_id,))
    assert replace(impact, deletion=replaced).replaces_saved_shortlist is True
    with pytest.raises(FrozenInstanceError):
        impact.deletion = replaced


@pytest.mark.parametrize(
    ("passage", "rubric"),
    [
        (SongPassage(PassagePlanRevision("plan", "2"), PASSAGE.scripture), RUBRIC),
        (PASSAGE, replace(RUBRIC, revision="2")),
        (PASSAGE, replace(RUBRIC, criteria="A different scoring rule.")),
    ],
)
def test_a_comparison_enforces_comparable_rubric_and_passage(
    passage: SongPassage, rubric: ProducerRubric
) -> None:
    with pytest.raises(ValueError, match="same song passage and rubric revision"):
        FinalistList.create(PASSAGE, RUBRIC, (reviewed_take(80, passage, rubric),))


def test_restoring_a_finalist_list_preserves_the_audition_order_and_choice() -> None:
    earlier = FinalistEntry(
        "earlier", PASSAGE, AudioRevisionRef("take-1", "a"), RUBRIC, 80, "Clear"
    )
    later = FinalistEntry(
        "later", PASSAGE, AudioRevisionRef("take-2", "b"), RUBRIC, 80, "Sings well"
    )
    shortlist = FinalistList.reconstitute("list-1", PASSAGE, RUBRIC, (later, earlier))
    restored = KeeperSelection(shortlist, earlier)

    assert restored.shortlist.list_id == "list-1"
    assert restored.shortlist.song_passage == PASSAGE
    assert restored.shortlist.rubric == RUBRIC
    assert restored.shortlist.finalists == (later, earlier)
    assert restored.keeper == earlier
    with pytest.raises(FrozenInstanceError):
        earlier.score = 100
    with pytest.raises(FrozenInstanceError):
        restored.keeper = later
    with pytest.raises(FrozenInstanceError):
        restored.shortlist = replace(shortlist, list_id="other")
    with pytest.raises(FrozenInstanceError):
        restored.shortlist.finalists = (earlier,)
    with pytest.raises(ValueError, match="exact audio revisions"):
        shortlist.choose_keeper(
            AudioRevisionRef(earlier.audio_revision.take_id, "repair")
        )
    with pytest.raises(ValueError, match="exact finalist"):
        KeeperSelection(shortlist, replace(earlier, review_id="different"))


def test_a_saved_list_rejects_invalid_entries() -> None:
    eligible = FinalistEntry(
        "review-1", PASSAGE, AudioRevisionRef("take-1", "a"), RUBRIC, 80, "Clear"
    )
    better = FinalistEntry(
        "review-2", PASSAGE, AudioRevisionRef("take-2", "b"), RUBRIC, 90, "Sings well"
    )
    with pytest.raises(ValueError, match="descending score"):
        FinalistList.reconstitute("list", PASSAGE, RUBRIC, (eligible, better))
    with pytest.raises(ValueError, match="only one finalist slot"):
        FinalistList.reconstitute("list", PASSAGE, RUBRIC, (eligible, eligible))
    for score in (None, True, -1, 87.5, 101):
        with pytest.raises(ValueError, match="whole-number score"):
            replace(eligible, score=score)
    for score in (0, 100):
        assert replace(eligible, score=score).score == score
    with pytest.raises(ValueError, match="reason"):
        replace(eligible, reason=" ")
    with pytest.raises(ValueError, match="same song passage and rubric"):
        FinalistList.reconstitute(
            "list",
            PASSAGE,
            RUBRIC,
            (replace(eligible, rubric=replace(RUBRIC, name="Other")),),
        )


@pytest.mark.parametrize("field", ["name", "revision", "criteria"])
def test_a_producer_rubric_needs_a_name_revision_and_criteria(field: str) -> None:
    with pytest.raises(ValueError, match="name, revision, and listening criteria"):
        replace(RUBRIC, **{field: "  "})
    with pytest.raises(FrozenInstanceError):
        setattr(RUBRIC, field, "other")


@pytest.mark.parametrize(
    ("eligible", "score", "reason", "message"),
    [
        (True, 88, " ", "reason"),
        (True, None, "Audible lyrics.", "whole-number score"),
        (True, -1, "Audible lyrics.", "whole-number score"),
        (True, 101, "Audible lyrics.", "whole-number score"),
        (True, True, "Audible lyrics.", "whole-number score"),
        (True, 87.5, "Audible lyrics.", "whole-number score"),
        (False, 0, "Unclear lyrics.", "no ranking score"),
    ],
)
def test_judgments_separate_eligibility_from_a_comparable_score(
    eligible: bool, score: int | float | None, reason: str, message: str
) -> None:
    baseline = reviewed_take(80)
    with pytest.raises(ValueError, match=message):
        RubricReview.reconstitute(
            "judgment",
            PASSAGE,
            baseline.audio_revision,
            baseline.arrangement_revision,
            RUBRIC,
            eligible,
            score,
            reason,
            None,
            DATE,
        )


@pytest.mark.parametrize("score", [0, 100])
def test_reopening_a_judgment_preserves_its_exact_identity_and_evidence(
    score: int,
) -> None:
    original = reviewed_take(score)
    saved = RubricReview.reconstitute(
        "judgment",
        PASSAGE,
        original.audio_revision,
        original.arrangement_revision,
        RUBRIC,
        True,
        score,
        "Lyrics were clear.",
        "support",
        DATE,
    )

    assert saved.review_id == "judgment"
    assert saved.song_passage == PASSAGE
    assert saved.audio_revision == original.audio_revision
    assert saved.arrangement_revision == original.arrangement_revision
    assert saved.rubric == RUBRIC
    assert saved.eligible is True
    assert saved.score == score
    assert saved.reason == "Lyrics were clear."
    assert saved.blind_review_id == "support"
    assert saved.created_at == DATE
    with pytest.raises(FrozenInstanceError):
        saved.reason = "a different reason"
    with pytest.raises(ValueError, match="UTC"):
        replace(saved, created_at=DATE.astimezone(timezone(timedelta(hours=1))))
    with pytest.raises(ValueError, match="UTC"):
        replace(saved, created_at=DATE.replace(tzinfo=None))


def test_a_repair_needs_its_own_full_mix_and_join_audition() -> None:
    arrangement = arrangement_for()
    take = Take.create(arrangement.revision, "a" * 64)
    original = take.original_audio.ref
    repaired = take.record_repair(original, "b" * 64, 3000, (800,))
    child = repaired.repairs[0].ref

    def review(full_mix_heard: bool, **audition: bool) -> RubricReview:
        return RubricReview.create(
            take=repaired,
            arrangement=arrangement,
            audio_revision=child,
            rubric=RUBRIC,
            eligible=True,
            score=88,
            reason="Clearer lyrics.",
            full_mix_heard=full_mix_heard,
            **audition,
        )

    with pytest.raises(ValueError, match="complete mix"):
        review(False, joins_heard=True)
    with pytest.raises(ValueError, match="repair joins"):
        review(True)
    accepted = review(True, joins_heard=True)
    assert accepted.audio_revision == child
    assert accepted.arrangement_revision == arrangement.revision
    assert accepted.created_at.utcoffset() == timedelta(0)
    assert review(True, joins_heard=True).review_id != accepted.review_id


def test_blind_evidence_must_cite_the_same_recording_and_arrangement() -> None:
    arrangement = arrangement_for()
    take = Take.create(arrangement.revision, "a" * 64)
    revision = take.original_audio.ref
    blind = TakeReview.create(
        take,
        arrangement,
        ListenerObservation(revision, "Whisper", EvidenceSource.FULL_MIX, ()),
    )
    repaired = take.record_repair(revision, "b" * 64, 3000, ())
    child = repaired.repairs[0].ref

    def review(audio: AudioRevisionRef, evidence: TakeReview | None) -> RubricReview:
        return RubricReview.create(
            take=repaired,
            arrangement=arrangement,
            audio_revision=audio,
            rubric=RUBRIC,
            eligible=False,
            score=None,
            reason="The chorus is unclear.",
            full_mix_heard=True,
            blind_review=evidence,
        )

    evidence = replace(
        blind,
        arrangement_revision=replace(blind.arrangement_revision),
        observation=replace(blind.observation, audio_revision=replace(revision)),
    )
    assert review(revision, evidence).blind_review_id == blind.review_id
    assert review(child, None).blind_review_id is None
    with pytest.raises(ValueError, match="same audio and arrangement"):
        review(child, blind)
    unexpected = replace(blind, arrangement_revision=arrangement_for().revision)
    with pytest.raises(ValueError, match="same audio and arrangement"):
        review(revision, unexpected)
    with pytest.raises(ValueError, match="different audio revision"):
        review(AudioRevisionRef(take.original_audio.ref.take_id, "unregistered"), None)
