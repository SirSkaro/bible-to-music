from dataclasses import FrozenInstanceError, replace
from unittest.mock import create_autospec

import pytest

from bible_music.app.take_review.commands import (
    ListenToTakeCommand,
    ResumeAutomaticReviewCommand,
)
from bible_music.app.take_review.errors import (
    TakeAudioUnavailable,
    TakeReviewInputNotFound,
)
from bible_music.app.take_review.listen_to_take import (
    ListenToTake,
    ListPendingReviews,
    ResumeAutomaticReview,
)
from bible_music.app.take_review.ports.outbound import (
    AutomaticReviewStore,
    BlindListener,
    TakeReviewLookup,
    TakeReviewStore,
    VerifiedTakeAudio,
)
from bible_music.app.take_review.queries import ListPendingReviewsQuery
from bible_music.app.take_review.views import (
    AuditionWindowView,
    ExpectedWordView,
    FindingView,
    TimingPrecisionView,
)
from bible_music.app.views import TakeAudioReferenceView
from bible_music.domain.take import AudioRevisionRef
from bible_music.domain.take_review import EvidenceSource, ListenerObservation

pytestmark = [pytest.mark.unit, pytest.mark.q2]


def test_listen_command_preserves_its_requested_audio_revision() -> None:
    command = ListenToTakeCommand(AudioRevisionRef("take", "original"))

    with pytest.raises(FrozenInstanceError, match="audio_revision"):
        command.audio_revision = AudioRevisionRef("take", "another revision")


def test_a_blind_listener_supplies_evidence_for_the_exact_registered_take(
    registered_take: tuple[TakeReviewLookup, ListenerObservation],
) -> None:
    lookup, observation = registered_take
    revision = observation.audio_revision
    audio = create_autospec(VerifiedTakeAudio, instance=True, spec_set=True)
    audio.read_audio.return_value = b"full mix"
    listener = create_autospec(BlindListener, instance=True, spec_set=True)
    listener.listen.return_value = "canned model", observation.words
    store = create_autospec(TakeReviewStore, instance=True, spec_set=True)

    store.save_if_absent.side_effect = lambda review: review

    result = ListenToTake(lookup, audio, listener, store)(ListenToTakeCommand(revision))

    audio.read_audio.assert_called_once_with(revision)
    listener.listen.assert_called_once()
    recorded_audio, clip_id = listener.listen.call_args.args
    assert recorded_audio == b"full mix"
    assert clip_id.startswith("clip-")
    assert result.review_id not in clip_id
    assert revision.take_id not in clip_id
    assert result.screening.assessments[0].judgment == "differs"
    assert result.findings == (
        FindingView(
            (ExpectedWordView("with", 12, 0),),
            AuditionWindowView(220, 1100, TimingPrecisionView.INFERRED),
            "Check whether the singer or the listener skipped the words.",
        ),
    )
    store.save_if_absent.assert_called_once()
    (recorded,) = store.save_if_absent.call_args.args
    assert recorded.review_id == result.review_id
    assert recorded.audio_revision == revision
    assert recorded.observation.source is EvidenceSource.FULL_MIX
    assert recorded.observation.listener == "canned model"


def test_listener_failure_leaves_the_review_store_untouched(
    registered_take: tuple[TakeReviewLookup, ListenerObservation],
) -> None:
    lookup, observation = registered_take
    audio = create_autospec(VerifiedTakeAudio, instance=True, spec_set=True)
    audio.read_audio.return_value = b"full mix"
    listener = create_autospec(BlindListener, instance=True, spec_set=True)
    listener.listen.side_effect = RuntimeError("Listener unavailable")
    store = create_autospec(TakeReviewStore, instance=True, spec_set=True)
    listen = ListenToTake(lookup, audio, listener, store)

    with pytest.raises(RuntimeError, match="Listener unavailable"):
        listen(ListenToTakeCommand(observation.audio_revision))

    store.save_if_absent.assert_not_called()


def test_an_unavailable_audio_revision_is_rejected_before_listening(
    registered_take: tuple[TakeReviewLookup, ListenerObservation],
) -> None:
    lookup, observation = registered_take
    audio = create_autospec(VerifiedTakeAudio, instance=True, spec_set=True)
    audio.read_audio.side_effect = TakeAudioUnavailable(
        "WAV differs from the requested revision"
    )
    listener = create_autospec(BlindListener, instance=True, spec_set=True)
    store = create_autospec(TakeReviewStore, instance=True, spec_set=True)

    with pytest.raises(TakeAudioUnavailable, match="WAV differs"):
        ListenToTake(lookup, audio, listener, store)(
            ListenToTakeCommand(observation.audio_revision)
        )

    listener.listen.assert_not_called()
    store.save_if_absent.assert_not_called()


def test_a_take_with_an_unavailable_arrangement_cannot_start_listening(
    registered_take: tuple[TakeReviewLookup, ListenerObservation],
) -> None:
    _, observation = registered_take
    lookup = create_autospec(TakeReviewLookup, instance=True, spec_set=True)
    lookup.load.side_effect = KeyError("arrangement revision")
    audio = create_autospec(VerifiedTakeAudio, instance=True, spec_set=True)
    audio.read_audio.return_value = b"full mix"
    listener = create_autospec(BlindListener, instance=True, spec_set=True)
    listener.listen.return_value = "canned model", observation.words
    listen = ListenToTake(
        lookup,
        audio,
        listener,
        create_autospec(TakeReviewStore, instance=True, spec_set=True),
    )

    with pytest.raises(TakeReviewInputNotFound, match="arrangement is unavailable"):
        listen(ListenToTakeCommand(observation.audio_revision))

    listener.listen.assert_not_called()


@pytest.mark.parametrize(
    ("arrangement_revision", "audio_revision", "message"),
    [
        ("2", "original", "arrangement revision"),
        ("1", "repair", "different audio revision"),
    ],
)
def test_live_review_rejects_unrelated_revisions_before_listening(
    registered_take: tuple[TakeReviewLookup, ListenerObservation],
    arrangement_revision: str,
    audio_revision: str,
    message: str,
) -> None:
    prepared, observation = registered_take
    take, arrangement = prepared.load(observation.audio_revision)
    unrelated_take = replace(
        take,
        arrangement_revision=replace(
            take.arrangement_revision, revision=arrangement_revision
        ),
        original_audio=replace(
            take.original_audio,
            ref=replace(take.original_audio.ref, revision=audio_revision),
        ),
    )
    lookup = create_autospec(TakeReviewLookup, instance=True, spec_set=True)
    lookup.load.return_value = unrelated_take, arrangement
    audio = create_autospec(VerifiedTakeAudio, instance=True, spec_set=True)
    audio.read_audio.return_value = b"full mix"
    listener = create_autospec(BlindListener, instance=True, spec_set=True)
    listener.listen.return_value = "canned model", observation.words
    listen = ListenToTake(
        lookup,
        audio,
        listener,
        create_autospec(TakeReviewStore, instance=True, spec_set=True),
    )

    with pytest.raises(ValueError, match=message):
        listen(ListenToTakeCommand(observation.audio_revision))

    listener.listen.assert_not_called()


def test_resuming_an_original_is_independent_of_a_deliberate_second_opinion(
    registered_take: tuple[TakeReviewLookup, ListenerObservation],
) -> None:
    lookup, observation = registered_take
    ref = observation.audio_revision
    audio = create_autospec(VerifiedTakeAudio, instance=True)
    audio.read_audio.return_value = b"the original"
    listener = create_autospec(BlindListener, instance=True)
    listener.listen.return_value = "local", observation.words
    store = create_autospec(AutomaticReviewStore, instance=True)
    store.pending_originals.return_value = (ref,)
    store.complete_automatic_review.return_value = True
    pending = ListPendingReviews(store)(ListPendingReviewsQuery())
    assert pending.originals == (TakeAudioReferenceView(ref.take_id, ref.revision),)
    resume = ResumeAutomaticReview(lookup, audio, listener, store)
    result = resume(ResumeAutomaticReviewCommand(ref))
    listener.listen.assert_called_once()
    content, neutral = listener.listen.call_args.args
    assert content == b"the original" and neutral.startswith("clip-")
    assert ref.take_id not in neutral
    (saved,) = store.complete_automatic_review.call_args.args
    assert saved.audio_revision == ref
    assert saved.observation.source == EvidenceSource.FULL_MIX
    assert saved.observation.words == observation.words
    assert result.saved is not None
    assert result.saved.review_id == saved.review_id
    assert result.saved.listener == "local"
    assert result.saved.created_at == saved.created_at.isoformat(
        timespec="microseconds"
    )

    store.pending_originals.return_value = ()
    assert resume(ResumeAutomaticReviewCommand(ref)).saved is None
    listener.listen.assert_called_once()
    store.complete_automatic_review.assert_called_once()


def test_an_original_retired_during_listening_is_never_announced_as_saved(
    registered_take: tuple[TakeReviewLookup, ListenerObservation],
) -> None:
    lookup, observation = registered_take
    ref = observation.audio_revision
    store = create_autospec(AutomaticReviewStore, instance=True)
    store.pending_originals.return_value = (ref,)
    store.complete_automatic_review.return_value = False
    listener = create_autospec(BlindListener, instance=True)
    listener.listen.return_value = "local", observation.words
    resume = ResumeAutomaticReview(
        lookup, create_autospec(VerifiedTakeAudio, instance=True), listener, store
    )
    assert (
        resume(ResumeAutomaticReviewCommand(replace(ref, revision="repair"))).saved
        is None
    )
    assert (
        resume(ResumeAutomaticReviewCommand(replace(ref, take_id="another"))).saved
        is None
    )
    listener.listen.assert_not_called()
    assert resume(ResumeAutomaticReviewCommand(ref)).saved is None
    store.complete_automatic_review.assert_called_once()
