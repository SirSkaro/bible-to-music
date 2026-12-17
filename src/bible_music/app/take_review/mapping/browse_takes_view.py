from collections import defaultdict

from bible_music.app.song_passage_view import to_song_passage_view
from bible_music.domain.scripture import SongPassage

from ..views import BrowseTakesView, SongPassageTakesView


def to_browse_takes_view(
    registered_takes: tuple[tuple[SongPassage, str], ...],
) -> BrowseTakesView:
    grouped: defaultdict[SongPassage, list[str]] = defaultdict(list)
    for passage, take_id in registered_takes:
        grouped[passage].append(take_id)

    return BrowseTakesView(
        tuple(
            SongPassageTakesView(to_song_passage_view(passage), tuple(take_ids))
            for passage, take_ids in grouped.items()
        )
    )
