import pytest

from bible_music.app.passage_planning.commands import SavePassageCommand
from bible_music.app.passage_planning.errors import (
    InvalidPassagePlan,
    InvalidSourceEndpoint,
    PassageNotFound,
)
from bible_music.app.passage_planning.ports.outbound import ScriptureLookup
from bible_music.app.passage_planning.save_passage import SavePassage
from bible_music.domain.passage_plan import (
    BoundaryConflictKind,
    PassagePlan,
    PermittedEnding,
    ScriptureWord,
    SongBoundaryPolicy,
    WordEnding,
)
from bible_music.domain.scripture import ScriptureText, VerseReference
from bible_music.domain.scripture_parsing import GreedyScriptureParser

pytestmark = [pytest.mark.unit, pytest.mark.q2]


class Scripture:
    def resolve(self, reference: str) -> tuple[VerseReference, ...]:
        if reference != "Example 1:1":
            raise KeyError(reference)
        return (VerseReference("Example", 1, 1),)


class Plans:
    def __init__(self) -> None:
        self.saved: list[PassagePlan] = []

    def save(self, plan: PassagePlan) -> None:
        self.saved.append(plan)


def test_producer_saves_a_valid_passage_plan_with_a_pin() -> None:
    plans = Plans()
    scripture: ScriptureLookup = Scripture()

    saved = SavePassage(scripture, GreedyScriptureParser(), plans)(
        SavePassageCommand(
            " Studio translation ",
            "Example 1:1",
            "1 Sing;\nremember. ",
            SongBoundaryPolicy(PermittedEnding.SENTENCE_OR_SEMICOLON),
            pins=frozenset({1}),
        )
    )

    (plan,) = plans.saved
    assert plan.approval.scripture == ScriptureText(
        "Studio translation",
        "1 Sing;\nremember. ",
        (
            ScriptureWord("Sing;", "Example 1:1", WordEnding.SEMICOLON),
            ScriptureWord("remember.", "Example 1:1", WordEnding.SENTENCE, True),
        ),
    )
    assert saved.plan_id == plan.plan_id
    assert saved.reference == "Example 1:1"
    assert saved.translation == "Studio translation"
    assert saved.edition_id == plan.source.edition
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
        "Studio translation",
        "Example 1:1",
        "1 Sing; remember.",
        SongBoundaryPolicy(PermittedEnding.SENTENCE),
        pins=frozenset({1}),
    )
    with pytest.raises(InvalidPassagePlan) as error:
        SavePassage(Scripture(), GreedyScriptureParser(), plans)(command)

    (conflict,) = error.value.preview.conflicts
    assert conflict.kind is BoundaryConflictKind.PIN
    assert conflict.position == 1
    assert plans.saved == []


def test_a_nonexistent_source_passage_cannot_be_saved() -> None:
    plans = Plans()
    command = SavePassageCommand(
        "Studio translation",
        "Titus 4",
        "1 Sing.",
        SongBoundaryPolicy(PermittedEnding.ANY_WORD),
    )
    with pytest.raises(PassageNotFound, match="Titus 4"):
        SavePassage(Scripture(), GreedyScriptureParser(), plans)(command)
    assert plans.saved == []


@pytest.mark.parametrize("reference", ["Example 1:1", "Example 1:1a"])
def test_saving_a_partial_verse_keeps_the_chosen_words_and_the_original_paste(
    reference: str,
) -> None:
    plans = Plans()
    saved = SavePassage(Scripture(), GreedyScriptureParser(), plans)(
        SavePassageCommand(
            "Studio translation",
            reference,
            "1 We sing. Then listen.",
            SongBoundaryPolicy(PermittedEnding.SENTENCE),
            source_stop=2,
        )
    )

    (plan,) = plans.saved
    assert plan.approval.scripture == ScriptureText(
        "Studio translation",
        "1 We sing. Then listen.",
        (
            ScriptureWord("We", "Example 1:1"),
            ScriptureWord("sing.", "Example 1:1", WordEnding.SENTENCE),
        ),
    )
    assert (saved.reference, saved.stop, saved.song_passages[0].text) == (
        "Example 1:1a",
        2,
        "We sing.",
    )


@pytest.mark.parametrize(
    ("source_stop", "message"),
    [
        (None, "Choose the last word"),
        (0, "in the pasted Scripture"),
        (-1, "in the pasted Scripture"),
        (2, "inside the final verse"),
        (3, "in the pasted Scripture"),
    ],
    ids=["unset", "empty-span", "before-the-paste", "whole-verse", "past-the-paste"],
)
def test_saving_a_partial_reference_requires_an_interior_endpoint(
    source_stop: int | None, message: str
) -> None:
    plans = Plans()
    command = SavePassageCommand(
        "Studio translation",
        "Example 1:1a",
        "1 Sing. Listen.",
        SongBoundaryPolicy(PermittedEnding.ANY_WORD),
        source_stop=source_stop,
    )

    with pytest.raises(InvalidSourceEndpoint, match=message):
        SavePassage(Scripture(), GreedyScriptureParser(), plans)(command)
    assert plans.saved == []


def test_a_partial_verse_endpoint_conflicts_with_requiring_a_verse_ending() -> None:
    plans = Plans()
    command = SavePassageCommand(
        "Studio translation",
        "Example 1:1a",
        "1 Sing. Listen.",
        SongBoundaryPolicy(PermittedEnding.SENTENCE, require_verse_end=True),
        source_stop=1,
    )

    with pytest.raises(InvalidPassagePlan) as error:
        SavePassage(Scripture(), GreedyScriptureParser(), plans)(command)
    (conflict,) = error.value.preview.conflicts
    assert (conflict.kind, conflict.position, conflict.boundary.before.verse_end) == (
        BoundaryConflictKind.SOURCE_END,
        1,
        False,
    )
    assert plans.saved == []


def test_approval_checks_an_artist_cut_again_under_the_submitted_policy() -> None:
    plans = Plans()
    command = SavePassageCommand(
        "Studio",
        "Example 1:1",
        "1 Sing. We listen.",
        SongBoundaryPolicy(PermittedEnding.SENTENCE),
        pins=frozenset({1}),
        cuts=frozenset({2}),
    )
    with pytest.raises(InvalidPassagePlan) as error:
        SavePassage(Scripture(), GreedyScriptureParser(), plans)(command)

    (conflict,) = error.value.preview.conflicts
    assert conflict.kind is BoundaryConflictKind.PROPOSED_CUT
    assert conflict.position == 2
    assert not plans.saved
