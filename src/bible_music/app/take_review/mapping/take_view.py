from bible_music.domain.arrangement import Arrangement
from bible_music.domain.take import AudioRevision, Take

from ..views import (
    ArrangementPlacementView,
    ArrangementView,
    AudioRevisionView,
    TakeView,
)
from .song_passage_view import to_song_passage_view


def to_take_view(
    take: Take, arrangement: Arrangement, selected: AudioRevision
) -> TakeView:
    passage = arrangement.song_passage
    scripture = passage.scripture
    start = scripture.start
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
        selected.ref.take_id,
        selected.ref.revision,
        take.arrangement_revision.arrangement_id,
        take.arrangement_revision.revision,
        ArrangementView(placements),
        to_song_passage_view(passage),
        tuple(_audio_revision_view(item) for item in take.revisions),
    )


def _audio_revision_view(revision: AudioRevision) -> AudioRevisionView:
    return AudioRevisionView(
        revision.ref.revision,
        revision.parent.revision if revision.parent is not None else None,
        revision.join_cues_ms,
        revision.duration_ms,
    )
