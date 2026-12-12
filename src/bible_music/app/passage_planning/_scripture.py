from bible_music.domain.passage_plan import BibleEdition
from bible_music.domain.scripture import ScriptureRange

from .errors import PassageNotFound
from .ports.outbound import ScriptureLookup


def _resolve_passage(
    scripture: ScriptureLookup, edition_id: str, reference: str
) -> tuple[BibleEdition, ScriptureRange]:
    try:
        return scripture.resolve(edition_id, reference)
    except KeyError:
        raise PassageNotFound(
            f"Passage {reference!r} was not found in Bible edition {edition_id!r}."
        ) from None
