from dataclasses import FrozenInstanceError

import pytest

from bible_music.domain.arrangement import ArrangementRevision
from bible_music.domain.take import AudioRevisionRef, Take

pytestmark = [pytest.mark.unit, pytest.mark.q1]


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
