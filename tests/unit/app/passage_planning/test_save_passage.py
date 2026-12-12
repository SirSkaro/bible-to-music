import pytest

from bible_music.app.passage_planning.commands import SavePassageCommand
from bible_music.app.passage_planning.errors import InvalidPassagePlan, PassageNotFound
from bible_music.app.passage_planning.ports.outbound import ScriptureLookup
from bible_music.app.passage_planning.save_passage import SavePassage
from bible_music.domain.passage_plan import (
    BibleEdition,
    BoundaryConflictKind,
    PassagePlan,
    PermittedEnding,
    ScriptureWord,
    SongBoundaryPolicy,
    WordEnding,
)
from bible_music.domain.scripture import ScriptureRange

pytestmark = [pytest.mark.unit, pytest.mark.q2]


class Scripture:
    def resolve(
        self, edition_id: str, reference: str
    ) -> tuple[BibleEdition, ScriptureRange]:
        if (edition_id, reference) != ("synthetic", "1:1"):
            raise KeyError(reference)
        words = (
            ScriptureWord("Sing;", "1:1", WordEnding.SEMICOLON),
            ScriptureWord("remember.", "1:1", WordEnding.SENTENCE, True),
        )
        return BibleEdition(edition_id, words), ScriptureRange(edition_id, 0, 2)


class Plans:
    def __init__(self) -> None:
        self.saved: list[PassagePlan] = []

    def save(self, plan: PassagePlan) -> None:
        self.saved.append(plan)


def test_producer_saves_a_valid_passage_plan_with_a_pin() -> None:
    plans = Plans()
    scripture: ScriptureLookup = Scripture()

    saved = SavePassage(scripture, plans)(
        SavePassageCommand(
            "synthetic",
            "1:1",
            SongBoundaryPolicy(PermittedEnding.SENTENCE_OR_SEMICOLON),
            pins=frozenset({1}),
        )
    )

    (plan,) = plans.saved
    assert saved.plan_id == plan.plan_id
    assert saved.reference == "1:1"
    assert saved.edition_id == "synthetic"
    assert (saved.start, saved.stop) == (0, 2)
    assert [
        (song.start, song.stop, song.has_keeper) for song in saved.song_passages
    ] == [
        (0, 1, False),
        (1, 2, False),
    ]


def test_an_illegal_boundary_cannot_be_saved_even_without_a_preview() -> None:
    plans = Plans()
    command = SavePassageCommand(
        "synthetic",
        "1:1",
        SongBoundaryPolicy(PermittedEnding.SENTENCE),
        pins=frozenset({1}),
    )
    with pytest.raises(InvalidPassagePlan) as error:
        SavePassage(Scripture(), plans)(command)

    (conflict,) = error.value.preview.conflicts
    assert conflict.kind is BoundaryConflictKind.PIN
    assert conflict.position == 1
    assert plans.saved == []


def test_a_nonexistent_source_passage_cannot_be_saved() -> None:
    plans = Plans()
    command = SavePassageCommand(
        "synthetic", "Titus 4", SongBoundaryPolicy(PermittedEnding.ANY_WORD)
    )
    with pytest.raises(PassageNotFound, match="Titus 4"):
        SavePassage(Scripture(), plans)(command)
    assert plans.saved == []
