"""Export a verified copy of a reviewed audio revision."""

from .commands import ExportWavCommand
from .ports.outbound import WavExporter
from .views import ExportWavView


class ExportWav:
    def __init__(self, exporter: WavExporter) -> None:
        self._exporter = exporter

    def __call__(self, command: ExportWavCommand) -> ExportWavView:
        revision = command.audio_revision
        self._exporter.export_wav(revision, command.destination)
        return ExportWavView(revision.take_id, revision.revision, command.destination)
