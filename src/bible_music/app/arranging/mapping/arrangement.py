from bible_music.domain.arrangement import (
    Arrangement,
    RefrainPlacement,
    ScriptureEcho,
    ScriptureUse,
)
from bible_music.domain.creative_direction import Direction

from ..views import ArrangementView, BriefView, DirectionView, PlacementView


def _direction(choice: Direction) -> DirectionView:
    return DirectionView(choice.authority.value, choice.text)


def to_arrangement_view(arrangement: Arrangement) -> ArrangementView:
    treatment = arrangement.treatment
    if treatment is None:
        raise ValueError("An arrangement preview needs the producer’s brief.")
    brief = treatment.brief
    return ArrangementView(
        arrangement.revision.arrangement_id,
        arrangement.revision.revision,
        treatment.structure.value,
        treatment.genre,
        treatment.prompt,
        tuple(
            _placement(arrangement, index)
            for index in range(len(arrangement.placements))
        ),
        BriefView(
            _direction(brief.structure),
            _direction(brief.genre),
            _direction(brief.prompt),
            brief.latitude.value,
            brief.refrain,
        ),
    )


def _placement(arrangement: Arrangement, index: int) -> PlacementView:
    line = arrangement.placements[index]
    if isinstance(line, RefrainPlacement):
        return PlacementView(
            line.section, line.voice, line.text, "Custom refrain", None, None
        )
    match line.origin:
        case ScriptureEcho(placement):
            origin = f"Echo of {placement + 1}"
        case ScriptureUse.REPEAT:
            origin = "Repeat"
        case ScriptureUse.FIRST_USE:
            origin = "Scripture"
    return PlacementView(
        line.section,
        line.voice,
        " ".join(arrangement.placement_words(index)),
        origin,
        line.source.start,
        line.source.stop,
        line.overlaps_with,
    )
