from dataclasses import replace
from unittest.mock import create_autospec

import pytest

from bible_music.app.take_review.commands import (
    ChooseKeeperCommand,
    ExportKeeperCommand,
    RecordRubricReviewCommand,
)
from bible_music.app.take_review.errors import TakeReviewInputNotFound
from bible_music.app.take_review.keeper_selection import (
    ChooseKeeper,
    ExportKeeper,
    GetFinalists,
    GetKeeperSelection,
    RecordRubricReview,
)
from bible_music.app.take_review.ports.inbound import ExportWavPort
from bible_music.app.take_review.ports.outbound import (
    KeeperWriter,
    RubricReviewReader,
    RubricReviewWriter,
    SavedKeeperLookup,
    SavedTakeReviewLookup,
    TakeReviewLookup,
)
from bible_music.app.take_review.queries import (
    GetFinalistsQuery,
    GetKeeperSelectionQuery,
)
from bible_music.app.take_review.views import ExportWavView, ProducerRubricView
from bible_music.domain.finalist_list import FinalistList
from bible_music.domain.rubric_review import ProducerRubric, RubricReview
from bible_music.domain.take import AudioRevisionRef, Take
from bible_music.domain.take_review import ListenerObservation, TakeReview

pytestmark = [pytest.mark.unit, pytest.mark.q2]


def test_export_uses_the_saved_keeper_when_a_repair_is_selected(
    registered_take: tuple[TakeReviewLookup, ListenerObservation],
) -> None:
    originals, observation = registered_take
    original = observation.audio_revision
    take, arrangement = originals.load(original)
    repaired = take.record_repair(original, "a" * 64, 3000, ())
    repair = repaired.revisions[-1].ref
    lookup = create_autospec(TakeReviewLookup, instance=True)
    lookup.load.return_value = repaired, arrangement
    rubric = ProducerRubric("Scripture memory", "1", "Prefer clearly audible words.")
    review = RubricReview.create(
        take=take,
        arrangement=arrangement,
        audio_revision=original,
        rubric=rubric,
        eligible=True,
        score=80,
        reason="The full mix has clear words.",
        full_mix_heard=True,
    )
    store = create_autospec(SavedKeeperLookup, instance=True)
    store.find_keeper.return_value = FinalistList.create(
        arrangement.song_passage, rubric, (review,)
    ).choose_keeper(original)
    export = create_autospec(ExportWavPort, instance=True)
    export.return_value = ExportWavView(original.take_id, original.revision, "keep.wav")

    result = ExportKeeper(lookup, store, export)(
        ExportKeeperCommand(
            repair,
            "keep.wav",
            expected_keeper=AudioRevisionRef(original.take_id, original.revision),
        )
    )

    assert result.audio_revision == original.revision
    assert export.call_args.args[0].audio_revision == original
    store.find_keeper.assert_called_once_with(arrangement.song_passage)
    assert (
        ExportKeeper(lookup, store, export)(ExportKeeperCommand(repair, "keep.wav"))
        == result
    )
    export.reset_mock()
    with pytest.raises(TakeReviewInputNotFound, match="saved keeper changed"):
        ExportKeeper(lookup, store, export)(
            ExportKeeperCommand(repair, "keep.wav", expected_keeper=repair)
        )
    export.assert_not_called()


def test_recording_producer_judgment_keeps_its_evidence_and_exact_revisions(
    registered_take: tuple[TakeReviewLookup, ListenerObservation],
) -> None:
    lookup, observation = registered_take
    take, arrangement = lookup.load(observation.audio_revision)
    blind = TakeReview.create(take, arrangement, observation)
    blind_reviews = create_autospec(SavedTakeReviewLookup, instance=True)
    blind_reviews.find.return_value = blind
    reviews = create_autospec(RubricReviewWriter, instance=True)

    result = RecordRubricReview(lookup, blind_reviews, reviews)(
        RecordRubricReviewCommand(
            observation.audio_revision,
            "Scripture memory",
            "first",
            "Prefer audible words over accompaniment.",
            False,
            None,
            "The word is hard to hear.",
            True,
            False,
            blind.review_id,
        )
    )

    blind_reviews.find.assert_called_once_with(blind.review_id)
    (review,) = reviews.save_review.call_args.args
    assert review.review_id != blind.review_id
    assert result.review_id == review.review_id
    assert result.take_id == observation.audio_revision.take_id
    assert result.audio_revision == observation.audio_revision.revision
    assert result.arrangement_id == arrangement.revision.arrangement_id
    assert result.arrangement_revision == arrangement.revision.revision
    assert result.rubric == ProducerRubricView(
        "Scripture memory", "first", "Prefer audible words over accompaniment."
    )
    assert result.eligible is False
    assert result.score is None
    assert result.reason == "The word is hard to hear."
    assert result.blind_review_id == blind.review_id
    assert result.created_at == review.created_at.isoformat()


def test_producer_can_review_a_full_mix_without_a_blind_review(
    registered_take: tuple[TakeReviewLookup, ListenerObservation],
) -> None:
    lookup, observation = registered_take
    blind_reviews = create_autospec(SavedTakeReviewLookup, instance=True)
    reviews = create_autospec(RubricReviewWriter, instance=True)
    command = RecordRubricReviewCommand(
        observation.audio_revision,
        "Memory",
        "v1",
        "Keep clear words",
        True,
        87,
        "The words remain clear in the chorus.",
        True,
        False,
    )

    result = RecordRubricReview(lookup, blind_reviews, reviews)(command)

    blind_reviews.find.assert_not_called()
    assert result.blind_review_id is None
    assert result.score == 87


def test_citing_unavailable_blind_evidence_prevents_saving_a_review(
    registered_take: tuple[TakeReviewLookup, ListenerObservation],
) -> None:
    lookup, observation = registered_take
    blind_reviews = create_autospec(SavedTakeReviewLookup, instance=True)
    blind_reviews.find.return_value = None
    reviews = create_autospec(RubricReviewWriter, instance=True)

    with pytest.raises(
        TakeReviewInputNotFound, match="Blind review 'missing' was not found"
    ):
        RecordRubricReview(lookup, blind_reviews, reviews)(
            RecordRubricReviewCommand(
                observation.audio_revision,
                "Memory",
                "1",
                "Keep clear words",
                True,
                90,
                "Clear words",
                True,
                False,
                "missing",
            )
        )

    reviews.save_review.assert_not_called()


@pytest.fixture
def reviewed_takes(
    registered_take: tuple[TakeReviewLookup, ListenerObservation],
) -> tuple[TakeReviewLookup, ProducerRubric, tuple[RubricReview, RubricReview]]:
    originals, observation = registered_take
    original, arrangement = originals.load(observation.audio_revision)
    other = Take.create(arrangement.revision, "a" * 64)
    lookup = create_autospec(TakeReviewLookup, instance=True)
    lookup.load.side_effect = {
        observation.audio_revision: (original, arrangement),
        other.original_audio.ref: (other, arrangement),
    }.__getitem__
    rubric = ProducerRubric("Memory", "1", "Prefer audible lyrics in the full mix.")
    reviews = tuple(
        RubricReview.create(
            take=take,
            arrangement=arrangement,
            audio_revision=take.original_audio.ref,
            rubric=rubric,
            eligible=True,
            score=score,
            reason="Clear words throughout",
            full_mix_heard=True,
        )
        for take, score in ((original, 71), (other, 94))
    )
    return lookup, rubric, (reviews[0], reviews[1])


def test_finalists_can_be_limited_and_a_saved_keeper_can_be_reopened(
    reviewed_takes: tuple[
        TakeReviewLookup, ProducerRubric, tuple[RubricReview, RubricReview]
    ],
) -> None:
    lookup, rubric, (lower, higher) = reviewed_takes
    reviews = create_autospec(RubricReviewReader, instance=True)
    reviews.list_rubrics.return_value = (
        ProducerRubric("Memory", "old", "Old rule"),
        rubric,
    )
    reviews.current_reviews.return_value = (lower, higher)
    reviews.find_review.side_effect = {
        lower.review_id: lower,
        higher.review_id: higher,
    }.get
    writer = create_autospec(KeeperWriter, instance=True)
    keepers = create_autospec(SavedKeeperLookup, instance=True)
    keepers.find_keeper.return_value = None

    selection = GetKeeperSelection(lookup, reviews, keepers)
    query = GetKeeperSelectionQuery(lower.audio_revision)
    initial = selection(query)
    assert initial.saved is None
    assert tuple(item.revision for item in initial.rubrics) == ("old", "1")
    get_finalists = GetFinalists(lookup, reviews)
    top = get_finalists(GetFinalistsQuery(lower.audio_revision, "Memory", "1", 1))
    assert tuple(item.review_id for item in top.finalists) == (higher.review_id,)
    assert top.keeper is None
    default_request = GetFinalistsQuery(lower.audio_revision, "Memory", "1")
    assert default_request.count == 3
    offered = get_finalists(default_request)
    offered_ids = tuple(item.review_id for item in offered.finalists)
    assert offered_ids == (higher.review_id, lower.review_id)
    reviews.current_reviews.assert_called_with(lower.song_passage, rubric)

    chosen = ChooseKeeper(lookup, reviews, writer)(
        ChooseKeeperCommand(lower.audio_revision, offered_ids)
    )
    (saved,) = writer.save_keeper.call_args.args
    keepers.find_keeper.return_value = saved
    assert chosen.keeper is not None
    assert chosen.keeper.review_id == lower.review_id
    assert selection(query).saved == chosen


@pytest.mark.parametrize(("lower_id", "higher_id"), [("a", "z"), ("z", "a")])
def test_a_keeper_choice_requires_the_offered_finalists_in_order(
    reviewed_takes: tuple[
        TakeReviewLookup, ProducerRubric, tuple[RubricReview, RubricReview]
    ],
    lower_id: str,
    higher_id: str,
) -> None:
    lookup, _, (lower, higher) = reviewed_takes
    lower = replace(lower, review_id=lower_id)
    higher = replace(higher, review_id=higher_id)
    reviews = create_autospec(RubricReviewReader, instance=True)
    reviews.find_review.side_effect = {
        lower.review_id: lower,
        higher.review_id: higher,
    }.get
    keepers = create_autospec(KeeperWriter, instance=True)
    choose = ChooseKeeper(lookup, reviews, keepers)

    with pytest.raises(ValueError, match="from a list"):
        choose(ChooseKeeperCommand(lower.audio_revision, ()))
    with pytest.raises(ValueError, match="displayed order"):
        choose(
            ChooseKeeperCommand(
                lower.audio_revision, (lower.review_id, higher.review_id)
            )
        )
    with pytest.raises(TakeReviewInputNotFound, match="Rubric review 'missing'"):
        choose(ChooseKeeperCommand(lower.audio_revision, ("missing",)))

    keepers.save_keeper.assert_not_called()


def test_a_comparison_requires_a_known_revision_and_rubric(
    registered_take: tuple[TakeReviewLookup, ListenerObservation],
) -> None:
    lookup, observation = registered_take
    reviews = create_autospec(RubricReviewReader, instance=True)
    reviews.list_rubrics.return_value = (
        ProducerRubric("Different", "1", "Other rules"),
    )
    get = GetFinalists(lookup, reviews)

    with pytest.raises(TakeReviewInputNotFound, match="Audio revision 'unknown'"):
        get(
            GetFinalistsQuery(
                AudioRevisionRef("registered-take", "unknown"), "Memory", "1"
            )
        )
    with pytest.raises(TakeReviewInputNotFound, match="Rubric 'Memory' revision '1'"):
        get(GetFinalistsQuery(observation.audio_revision, "Memory", "1"))

    reviews.current_reviews.assert_not_called()


def test_export_requires_a_keeper_for_this_song_passage(
    registered_take: tuple[TakeReviewLookup, ListenerObservation],
) -> None:
    lookup, observation = registered_take
    keepers = create_autospec(SavedKeeperLookup, instance=True)
    keepers.find_keeper.return_value = None
    export = create_autospec(ExportWavPort, instance=True)

    with pytest.raises(TakeReviewInputNotFound, match="Choose a keeper"):
        ExportKeeper(lookup, keepers, export)(
            ExportKeeperCommand(observation.audio_revision, "keep.wav")
        )

    export.assert_not_called()
