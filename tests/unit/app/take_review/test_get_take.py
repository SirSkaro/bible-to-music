from unittest.mock import create_autospec

import pytest

from bible_music.app.take_review.errors import TakeReviewInputNotFound
from bible_music.app.take_review.get_take import GetTake
from bible_music.app.take_review.ports.outbound import TakeLookup
from bible_music.app.take_review.queries import GetTakeQuery
from bible_music.app.take_review.views import TakeView
from bible_music.domain.arrangement import ArrangementRevision
from bible_music.domain.take import AudioRevisionRef, Take

pytestmark = [pytest.mark.unit, pytest.mark.q2]


def test_open_returns_the_exact_registered_take() -> None:
    take = Take(
        ArrangementRevision("arrangement", "1"), AudioRevisionRef("take-8", "digest")
    )
    lookup = create_autospec(TakeLookup, instance=True)
    lookup.find_take.return_value = take

    opened = GetTake(lookup)(GetTakeQuery("take-8"))

    assert opened == TakeView("take-8", "digest", "arrangement", "1")
    lookup.find_take.assert_called_once_with("take-8")


def test_open_identifies_the_missing_take() -> None:
    lookup = create_autospec(TakeLookup, instance=True)
    lookup.find_take.side_effect = KeyError("unknown")

    with pytest.raises(TakeReviewInputNotFound, match="Take 'unknown' was not found"):
        GetTake(lookup)(GetTakeQuery("unknown"))
