from bible_music.app.song_passage_view import to_song_passage_view
from bible_music.domain.arrangement import (
    Arrangement,
    Placement,
    RefrainPlacement,
    ScriptureEcho,
)
from bible_music.domain.generation_request import GenerationRequest
from bible_music.domain.take import AudioRevision, Take

from ..views import (
    ArrangementPlacementView,
    ArrangementView,
    AudioRevisionView,
    GenerationView,
    PlacementOriginView,
    TakeView,
)


def to_take_view(
    take: Take,
    arrangement: Arrangement,
    selected: AudioRevision,
    generation: tuple[str, str, GenerationRequest] | None,
) -> TakeView:
    passage = arrangement.song_passage
    placements = tuple(
        _placement_view(placement, arrangement.placement_words(index))
        for index, placement in enumerate(arrangement.placements)
    )
    details = None
    if generation is not None:
        run_id, operation_id, request = generation
        details = GenerationView(
            run_id,
            operation_id,
            " · ".join(
                filter(
                    None,
                    (
                        request.generator.provider,
                        request.generator.engine,
                        request.generator.model,
                    ),
                )
            ),
            request.lyrics,
            request.settings,
            arrangement.treatment.prompt,
            request.prompt,
        )
    return TakeView(
        selected.ref.take_id,
        selected.ref.revision,
        take.arrangement_revision.arrangement_id,
        take.arrangement_revision.revision,
        ArrangementView(placements),
        to_song_passage_view(passage),
        tuple(_audio_revision_view(item) for item in take.revisions),
        details,
    )


def _placement_view(
    placement: Placement, words: tuple[str, ...]
) -> ArrangementPlacementView:
    if isinstance(placement, RefrainPlacement):
        return ArrangementPlacementView(
            placement.section, placement.voice, words, PlacementOriginView.REFRAIN
        )
    origin = placement.origin
    if isinstance(origin, ScriptureEcho):
        kind, echo_of = PlacementOriginView.ECHO, origin.earlier_placement
    else:
        kind, echo_of = PlacementOriginView(origin.value), None
    return ArrangementPlacementView(
        placement.section,
        placement.voice,
        words,
        kind,
        echo_of,
        placement.overlaps_with,
    )


def _audio_revision_view(revision: AudioRevision) -> AudioRevisionView:
    repair = revision.repair
    if repair is None:
        return AudioRevisionView(revision.ref.revision, None, (), None)
    return AudioRevisionView(
        revision.ref.revision,
        repair.parent.revision,
        repair.join_cues_ms,
        repair.duration_ms,
    )
