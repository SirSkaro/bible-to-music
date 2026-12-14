from bible_music.domain.scripture import SongPassage

from ..views import SongPassageView


def to_song_passage_view(passage: SongPassage) -> SongPassageView:
    return SongPassageView(
        passage.plan_revision.plan_id,
        passage.plan_revision.revision,
        passage.scripture.edition,
        passage.scripture.start,
        passage.scripture.stop,
    )
