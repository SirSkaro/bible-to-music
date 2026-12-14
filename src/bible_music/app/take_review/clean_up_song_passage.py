from bible_music.app.deletion_impact import to_deletion_impact_view
from bible_music.app.views import DeletionImpactView

from .commands import CleanUpSongPassageCommand
from .mapping.song_passage_cleanup import to_song_passage_cleanup_view
from .ports.outbound import SongPassageCleanupPreview, SongPassageCleanupWriter
from .queries import PreviewSongPassageCleanupQuery
from .views import SongPassageCleanupView


class PreviewSongPassageCleanup:
    def __init__(self, storage: SongPassageCleanupPreview) -> None:
        self._storage = storage

    def __call__(self, query: PreviewSongPassageCleanupQuery) -> SongPassageCleanupView:
        impact = self._storage.preview_song_passage_cleanup(
            query.song_passage, query.retention
        )
        return to_song_passage_cleanup_view(impact)


class CleanUpSongPassage:
    def __init__(self, storage: SongPassageCleanupWriter) -> None:
        self._storage = storage

    def __call__(self, command: CleanUpSongPassageCommand) -> DeletionImpactView:
        impact = self._storage.clean_up_song_passage(
            command.song_passage, command.retention, command.expected_shortlist_id
        )
        return to_deletion_impact_view(impact)
