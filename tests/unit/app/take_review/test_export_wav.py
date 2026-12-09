from unittest.mock import Mock

import pytest

from bible_music.app.take_review.commands import ExportWavCommand
from bible_music.app.take_review.errors import TakeAudioUnavailable
from bible_music.app.take_review.export_wav import ExportWav
from bible_music.app.take_review.ports.outbound import VerifiedTakeAudio, WavExporter
from bible_music.app.take_review.views import ExportWavView
from bible_music.domain.take import AudioRevisionRef

pytestmark = [pytest.mark.unit, pytest.mark.q2]


def test_producer_exports_the_requested_audio_revision() -> None:
    audio = Mock(spec=VerifiedTakeAudio)
    audio.read_audio.return_value = b"verified WAV"
    exporter = Mock(spec=WavExporter)
    revision = AudioRevisionRef("take-2", "approved-audio")

    exported = ExportWav(audio, exporter)(
        ExportWavCommand(revision, "/exports/song.wav")
    )

    audio.read_audio.assert_called_once_with(revision)
    exporter.export_wav.assert_called_once_with(b"verified WAV", "/exports/song.wav")
    assert exported == ExportWavView("take-2", "approved-audio", "/exports/song.wav")


def test_unavailable_audio_leaves_the_export_destination_untouched() -> None:
    audio = Mock(spec=VerifiedTakeAudio)
    audio.read_audio.side_effect = TakeAudioUnavailable("WAV unavailable.")
    exporter = Mock(spec=WavExporter)
    revision = AudioRevisionRef("take-2", "approved-audio")

    with pytest.raises(TakeAudioUnavailable, match="WAV unavailable"):
        ExportWav(audio, exporter)(ExportWavCommand(revision, "/exports/song.wav"))

    exporter.export_wav.assert_not_called()
