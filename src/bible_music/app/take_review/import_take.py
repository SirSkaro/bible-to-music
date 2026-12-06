from bible_music.domain.take import Take

from .commands import ImportTakeCommand
from .mapping.imported_take_view import to_imported_take_view
from .ports.outbound import ImportedTakeStore, TakeImportSource
from .views import ImportedTakeView


class ImportTake:
    def __init__(self, source: TakeImportSource, store: ImportedTakeStore) -> None:
        self._source = source
        self._store = store

    def __call__(self, command: ImportTakeCommand) -> ImportedTakeView:
        audio_revision, arrangement, wav_location = self._source.read(
            command.manifest_path
        )
        take = Take(arrangement.revision, audio_revision)
        self._store.register(take, arrangement, wav_location)
        return to_imported_take_view(take)
