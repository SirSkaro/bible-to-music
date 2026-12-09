from unittest.mock import create_autospec

import pytest

from bible_music.app.take_review.errors import TakeAudioUnavailable
from bible_music.app.take_review.get_audition_audio import GetAuditionAudio
from bible_music.app.take_review.ports.outbound import VerifiedTakeAudio
from bible_music.app.take_review.queries import GetAuditionAudioQuery
from bible_music.app.take_review.views import AuditionAudioView
from bible_music.domain.take import AudioRevisionRef

pytestmark = [pytest.mark.unit, pytest.mark.q2]


def test_audition_loads_the_requested_audio_revision() -> None:
    revision = AudioRevisionRef("take-2", "reviewed-audio")
    verified = create_autospec(VerifiedTakeAudio, instance=True, spec_set=True)
    verified.read_audio.return_value = b"verified WAV"

    audio = GetAuditionAudio(verified)(GetAuditionAudioQuery(revision))

    verified.read_audio.assert_called_once_with(revision)
    assert audio == AuditionAudioView("take-2", "reviewed-audio", b"verified WAV")


def test_audition_reports_an_unavailable_audio_revision() -> None:
    revision = AudioRevisionRef("take-2", "reviewed-audio")
    verified = create_autospec(VerifiedTakeAudio, instance=True, spec_set=True)
    verified.read_audio.side_effect = TakeAudioUnavailable("WAV unavailable.")

    with pytest.raises(TakeAudioUnavailable, match="WAV unavailable"):
        GetAuditionAudio(verified)(GetAuditionAudioQuery(revision))
