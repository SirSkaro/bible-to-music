from dataclasses import FrozenInstanceError

import pytest

from bible_music.domain.production_deletion import DeletionImpact

pytestmark = [pytest.mark.unit, pytest.mark.q1]


def test_a_deletion_impact_has_an_immutable_recording_size() -> None:
    impact = DeletionImpact(("take-to-delete",), (), (), (), (), (), (), 180)

    with pytest.raises(FrozenInstanceError):
        impact.encoded_recording_bytes_to_remove = 0
