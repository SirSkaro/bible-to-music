from unittest.mock import Mock

import pytest

from bible_music.app.take_review.commands import ExportWavCommand
from bible_music.app.take_review.export_wav import ExportWav
from bible_music.app.take_review.ports.outbound import WavExporter
from bible_music.app.take_review.views import ExportWavView
from bible_music.domain.take import AudioRevisionRef

pytestmark = [pytest.mark.unit, pytest.mark.q2]


def test_producer_exports_the_requested_audio_revision() -> None:
    exporter = Mock(spec=WavExporter)
    revision = AudioRevisionRef("take-2", "approved-audio")

    exported = ExportWav(exporter)(ExportWavCommand(revision, "/exports/song.wav"))

    exporter.export_wav.assert_called_once_with(revision, "/exports/song.wav")
    assert exported == ExportWavView("take-2", "approved-audio", "/exports/song.wav")
