from dataclasses import FrozenInstanceError
from uuid import UUID

import pytest

from bible_music.domain.arrangement import ArrangementRevision
from bible_music.domain.take import AudioRevision, AudioRevisionRef, Take

pytestmark = [pytest.mark.unit, pytest.mark.q1]


def test_each_new_take_has_a_distinct_identity_for_the_same_recording() -> None:
    arrangement = ArrangementRevision("arrangement", "1")

    checksum = "e" * 64
    first = Take.create(arrangement, checksum)
    second = Take.create(arrangement, checksum)

    assert first.arrangement_revision == arrangement
    assert first.original_audio.sha256 == second.original_audio.sha256 == checksum
    first_ref = first.original_audio.ref
    second_ref = second.original_audio.ref
    assert first_ref.take_id != second_ref.take_id
    assert first_ref.revision != second_ref.revision
    assert UUID(first_ref.take_id).version == 4
    assert UUID(first_ref.revision).version == 4


def test_a_reconstituted_take_keeps_its_stored_identity_and_original_revision() -> None:
    arrangement = ArrangementRevision("arrangement", "1")

    checksum = "f" * 64
    restored = Take.reconstitute("stored-take", arrangement, "original", checksum)

    assert restored.original_audio.ref == AudioRevisionRef("stored-take", "original")
    assert restored.original_audio.sha256 == checksum
    assert restored.arrangement_revision == arrangement


def test_the_take_and_audio_reference_keep_the_original_identity() -> None:
    ref = AudioRevisionRef("take", "original")
    audio = AudioRevision(ref, "e" * 64)
    take = Take(ArrangementRevision("arrangement", "1"), audio)
    values = (
        (
            take,
            "original_audio",
            AudioRevision(AudioRevisionRef("take", "repair"), "f" * 64),
        ),
        (audio, "sha256", "f" * 64),
        (ref, "revision", "repair"),
    )

    for value, name, alternative in values:
        with pytest.raises(FrozenInstanceError):
            setattr(value, name, alternative)
