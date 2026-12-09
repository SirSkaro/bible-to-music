from collections import defaultdict

from bible_music.domain.scripture import SongPassage
from bible_music.domain.take import Take

from ..views import BrowseTakesView, SongPassageTakesView


def to_browse_takes_view(
    registered_takes: tuple[tuple[SongPassage, Take], ...],
) -> BrowseTakesView:
    grouped: defaultdict[SongPassage, list[str]] = defaultdict(list)
    for passage, take in registered_takes:
        grouped[passage].append(take.original_audio.ref.take_id)

    return BrowseTakesView(
        tuple(
            SongPassageTakesView(
                passage.plan_revision.plan_id,
                passage.plan_revision.revision,
                passage.scripture.edition,
                passage.scripture.start,
                passage.scripture.stop,
                tuple(take_ids),
            )
            for passage, take_ids in grouped.items()
        )
    )
