from dataclasses import FrozenInstanceError
from uuid import UUID

import pytest

from bible_music.domain.arrangement import ArrangementRevision
from bible_music.domain.take import AudioRevisionRef, Take

pytestmark = [pytest.mark.unit, pytest.mark.q1]


def test_each_new_take_has_a_distinct_identity_for_the_same_recording() -> None:
    arrangement = ArrangementRevision("arrangement", "1")

    first = Take.create(arrangement, "original")
    second = Take.create(arrangement, "original")

    assert first.arrangement_revision == arrangement
    assert first.original_audio.revision == "original"
    assert first.original_audio.take_id != second.original_audio.take_id
    assert UUID(first.original_audio.take_id).version == 4


def test_a_reconstituted_take_keeps_its_stored_identity_and_original_revision() -> None:
    arrangement = ArrangementRevision("arrangement", "1")

    restored = Take.reconstitute("stored-take", arrangement, "original")

    assert restored.original_audio == AudioRevisionRef("stored-take", "original")
    assert restored.arrangement_revision == arrangement


def test_the_take_and_audio_reference_keep_the_original_identity() -> None:
    audio = AudioRevisionRef("take", "original")
    take = Take(ArrangementRevision("arrangement", "1"), audio)
    values = (
        (take, "original_audio", AudioRevisionRef("take", "repair")),
        (audio, "revision", "repair"),
    )

    for value, name, alternative in values:
        with pytest.raises(FrozenInstanceError):
            setattr(value, name, alternative)
