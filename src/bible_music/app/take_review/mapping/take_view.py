from bible_music.domain.arrangement import Arrangement
from bible_music.domain.take import Take

from ..views import ArrangementPlacementView, ArrangementView, TakeView


def to_take_view(take: Take, arrangement: Arrangement) -> TakeView:
    start = arrangement.song_passage.scripture.start
    placements = tuple(
        ArrangementPlacementView(
            placement.section,
            placement.voice,
            arrangement.scripture_words[
                placement.source.start - start : placement.source.stop - start
            ],
            placement.repeat,
            echo_of=placement.echo_of,
            overlaps_with=placement.overlaps_with,
        )
        for placement in arrangement.placements
    )
    return TakeView(
        take.original_audio.ref.take_id,
        take.original_audio.ref.revision,
        take.arrangement_revision.arrangement_id,
        take.arrangement_revision.revision,
        ArrangementView(placements),
    )
