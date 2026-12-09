"""Export a verified copy of a reviewed audio revision."""

from .commands import ExportWavCommand
from .ports.outbound import VerifiedTakeAudio, WavExporter
from .views import ExportWavView


class ExportWav:
    def __init__(self, audio: VerifiedTakeAudio, exporter: WavExporter) -> None:
        self._audio = audio
        self._exporter = exporter

    def __call__(self, command: ExportWavCommand) -> ExportWavView:
        revision = command.audio_revision
        audio = self._audio.read_audio(revision)
        self._exporter.export_wav(audio, command.destination)
        return ExportWavView(revision.take_id, revision.revision, command.destination)
