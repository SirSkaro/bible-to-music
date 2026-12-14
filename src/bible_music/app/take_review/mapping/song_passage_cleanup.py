from bible_music.app.deletion_impact import to_deletion_impact_view
from bible_music.app.views import TakeAudioReferenceView
from bible_music.domain.production_deletion import SongPassageCleanupImpact

from ..views import SongPassageCleanupView


def to_song_passage_cleanup_view(
    impact: SongPassageCleanupImpact,
) -> SongPassageCleanupView:
    saved = impact.saved_selection
    keeper = saved.keeper.audio_revision
    return SongPassageCleanupView(
        saved.shortlist.list_id,
        TakeAudioReferenceView(keeper.take_id, keeper.revision),
        impact.retained_take_ids,
        to_deletion_impact_view(impact.deletion),
        impact.replaces_saved_shortlist,
    )
