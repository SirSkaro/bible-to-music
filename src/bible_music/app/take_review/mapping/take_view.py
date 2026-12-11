from bible_music.domain.arrangement import Arrangement
from bible_music.domain.take import AudioRevision, Take

from ..views import (
    ArrangementPlacementView,
    ArrangementView,
    AudioRevisionView,
    TakeView,
)


def to_take_view(
    take: Take, arrangement: Arrangement, selected: AudioRevision | None = None
) -> TakeView:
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
    revision = take.original_audio if selected is None else selected
    return TakeView(
        revision.ref.take_id,
        revision.ref.revision,
        take.arrangement_revision.arrangement_id,
        take.arrangement_revision.revision,
        ArrangementView(placements),
        tuple(_audio_revision_view(item) for item in take.revisions),
    )


def _audio_revision_view(revision: AudioRevision) -> AudioRevisionView:
    return AudioRevisionView(
        revision.ref.revision,
        revision.parent.revision if revision.parent is not None else None,
        revision.join_cues_ms,
        revision.duration_ms,
    )
