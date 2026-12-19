from hashlib import sha256
from unittest.mock import create_autospec

import pytest

from bible_music.app.take_review.commands import RegisterRepairCommand
from bible_music.app.take_review.errors import TakeReviewInputNotFound
from bible_music.app.take_review.ports.outbound import (
    AudioRevisionLookup,
    RepairWavReader,
    TakeRepairWriter,
    TakeReviewLookup,
)
from bible_music.app.take_review.register_repair import RegisterRepair
from bible_music.domain.generation_request import GenerationRequest, GeneratorIdentity
from bible_music.domain.take import AudioRevisionRef, Repair
from bible_music.domain.take_review import ListenerObservation

pytestmark = [pytest.mark.unit, pytest.mark.q2]


def test_registering_a_repair_opens_the_new_revision_of_the_same_performance(
    registered_take: tuple[TakeReviewLookup, ListenerObservation],
) -> None:
    originals, observation = registered_take
    lookup = create_autospec(AudioRevisionLookup, instance=True)
    lookup.load.side_effect = originals.load
    writer = create_autospec(TakeRepairWriter, instance=True)
    wavs = create_autospec(RepairWavReader, instance=True)
    wav = b"repaired recording"
    wavs.read.return_value = (wav, 3000)
    parent = observation.audio_revision
    _, arrangement = originals.load(parent)
    request = GenerationRequest(
        arrangement.revision,
        GeneratorIdentity("local", "Local voice"),
        "We sing",
        None,
        "Default",
    )
    lookup.generation_for_take.return_value = ("album", "original", request)

    opened = RegisterRepair(lookup, writer, wavs)(
        RegisterRepairCommand(parent, "rendered.wav", (800, 2200))
    )

    wavs.read.assert_called_once_with("rendered.wav")
    revision = writer.record_repair.call_args.args[0]
    writer.record_repair.assert_called_once_with(revision, wav)
    assert revision.repair == Repair(parent, 3000, (800, 2200))
    assert revision.sha256 == sha256(wav).hexdigest()
    lookup.generation_for_take.assert_called_once_with("registered-take")
    assert opened.generation is not None
    assert opened.generation.operation_id == "original"
    assert opened.take_id == "registered-take"
    assert opened.arrangement_revision == "1"
    original, repair = opened.audio_revisions
    assert original.revision == parent.revision
    assert opened.audio_revision == repair.revision == revision.ref.revision
    assert repair.parent_revision == original.revision
    assert repair.join_cues_ms == (800, 2200)
    assert repair.duration_ms == 3000


def test_unknown_parent_cannot_be_repaired(
    registered_take: tuple[TakeReviewLookup, ListenerObservation],
) -> None:
    originals, _ = registered_take
    lookup = create_autospec(AudioRevisionLookup, instance=True)
    lookup.load.side_effect = originals.load
    writer = create_autospec(TakeRepairWriter, instance=True)
    wavs = create_autospec(RepairWavReader, instance=True)

    with pytest.raises(
        TakeReviewInputNotFound, match="Parent audio revision 'unknown' was not found"
    ):
        RegisterRepair(lookup, writer, wavs)(
            RegisterRepairCommand(
                AudioRevisionRef("registered-take", "unknown"), "rendered.wav", ()
            )
        )

    writer.record_repair.assert_not_called()
    wavs.read.assert_not_called()


def test_registering_another_repair_selects_the_new_child_of_its_chosen_parent(
    registered_take: tuple[TakeReviewLookup, ListenerObservation],
) -> None:
    originals, observation = registered_take
    take, arrangement = originals.load(observation.audio_revision)
    repaired = take.record_repair(observation.audio_revision, "a" * 64, 3000, ())
    first_child = repaired.revisions[-1].ref
    lookup = create_autospec(AudioRevisionLookup, instance=True)
    lookup.generation_for_take.return_value = None
    lookup.load.return_value = (repaired, arrangement)
    writer = create_autospec(TakeRepairWriter, instance=True)
    wavs = create_autospec(RepairWavReader, instance=True)
    wavs.read.return_value = (b"new repair", 3000)

    opened = RegisterRepair(lookup, writer, wavs)(
        RegisterRepairCommand(first_child, "rendered.wav", ())
    )

    lookup.load.assert_called_once_with(first_child)
    original, first, new_repair = opened.audio_revisions
    assert (original.revision, first.revision) == (
        observation.audio_revision.revision,
        first_child.revision,
    )
    assert new_repair.parent_revision == first_child.revision
    assert opened.audio_revision == new_repair.revision
    assert writer.record_repair.call_args.args[0].ref.revision == new_repair.revision


def test_a_join_outside_the_repaired_wav_cannot_be_saved(
    registered_take: tuple[TakeReviewLookup, ListenerObservation],
) -> None:
    originals, observation = registered_take
    lookup = create_autospec(AudioRevisionLookup, instance=True)
    lookup.load.side_effect = originals.load
    writer = create_autospec(TakeRepairWriter, instance=True)
    wavs = create_autospec(RepairWavReader, instance=True)
    wavs.read.return_value = (b"repaired recording", 1500)

    with pytest.raises(ValueError, match="inside the repaired recording"):
        RegisterRepair(lookup, writer, wavs)(
            RegisterRepairCommand(observation.audio_revision, "rendered.wav", (1500,))
        )

    writer.record_repair.assert_not_called()
