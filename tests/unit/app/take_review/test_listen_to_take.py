from dataclasses import FrozenInstanceError
from unittest.mock import create_autospec

import pytest

from bible_music.app.take_review.commands import ListenToTakeCommand
from bible_music.app.take_review.listen_to_take import ListenToTake
from bible_music.app.take_review.ports.outbound import (
    BlindListener,
    TakeReviewLookup,
    VerifiedTakeAudio,
)
from bible_music.app.take_review.queries import AssessTakeQuery
from bible_music.app.take_review.views import (
    AuditionWindowView,
    FindingView,
    TimingPrecisionView,
)
from bible_music.domain.take import AudioRevisionRef
from bible_music.domain.take_review import EvidenceSource

from .test_saved_take_review import InMemoryReviewStore

pytestmark = [pytest.mark.unit, pytest.mark.q2]


def test_listen_command_preserves_its_requested_audio_revision() -> None:
    command = ListenToTakeCommand(AudioRevisionRef("take", "original"))

    with pytest.raises(FrozenInstanceError, match="audio_revision"):
        command.audio_revision = AudioRevisionRef("take", "another revision")


def test_a_blind_listener_supplies_evidence_for_the_exact_imported_take(
    replayed_take: tuple[TakeReviewLookup, AssessTakeQuery],
) -> None:
    lookup, assessment = replayed_take
    revision = assessment.audio_revision
    audio = create_autospec(VerifiedTakeAudio, instance=True, spec_set=True)
    audio.read_audio.return_value = b"full mix"
    listener = create_autospec(BlindListener, instance=True, spec_set=True)
    listener.listen.return_value = "canned model", assessment.observation.words
    store = InMemoryReviewStore()

    result = ListenToTake(lookup, audio, listener, store)(ListenToTakeCommand(revision))

    audio.read_audio.assert_called_once_with(revision)
    listener.listen.assert_called_once_with(b"full mix", f"clip-{result.review_id}")
    assert result.findings == (
        FindingView(
            "with", 12, 0, AuditionWindowView(220, 1100, TimingPrecisionView.INFERRED)
        ),
    )
    recorded = store.find(result.review_id)
    assert recorded is not None
    assert recorded.audio_revision == revision
    assert recorded.observation.source is EvidenceSource.FULL_MIX
    assert recorded.observation.listener == "canned model"


def test_an_unavailable_audio_revision_is_rejected_before_listening(
    replayed_take: tuple[TakeReviewLookup, AssessTakeQuery],
) -> None:
    lookup, assessment = replayed_take
    audio = create_autospec(VerifiedTakeAudio, instance=True, spec_set=True)
    audio.read_audio.side_effect = ValueError("WAV differs from the requested revision")
    listener = create_autospec(BlindListener, instance=True, spec_set=True)
    store = InMemoryReviewStore()

    with pytest.raises(ValueError, match="WAV differs"):
        ListenToTake(lookup, audio, listener, store)(
            ListenToTakeCommand(assessment.audio_revision)
        )

    listener.listen.assert_not_called()
