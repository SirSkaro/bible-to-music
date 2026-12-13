import pytest

from bible_music.app.passage_planning.ports.inbound import PreviewPassagePort
from bible_music.app.passage_planning.preview_passage import (
    PassageNotFound,
    PreviewPassage,
)
from bible_music.app.passage_planning.queries import PreviewPassageQuery
from bible_music.app.passage_planning.views import (
    BoundaryConflictKindView,
    BoundaryConflictView,
    PassagePlanPreviewView,
    ScriptureRangeView,
    ScriptureWordView,
    SongBoundaryView,
    VerseView,
    WordEndingView,
)
from bible_music.domain.passage_plan import PermittedEnding, SongBoundaryPolicy
from bible_music.domain.scripture import VerseReference
from bible_music.domain.scripture_parsing import GreedyScriptureParser

pytestmark = [pytest.mark.unit, pytest.mark.q2]


WORKED_EXAMPLE = (
    "1 At dawn the singers gathered 2 beside the river; "
    "3 then the bells rang. The choir waited; everyone listened. 4 Dr. Vale called, “Ready?”"
)


class InMemoryScripture:
    def resolve(self, reference: str) -> tuple[VerseReference, ...]:
        last = {"Example 1:1": 1, "Example 1:1–4": 4}[reference]
        return tuple(
            VerseReference("Example", 1, verse) for verse in range(1, last + 1)
        )


@pytest.fixture
def preview_passage() -> PreviewPassagePort:
    return PreviewPassage(InMemoryScripture(), GreedyScriptureParser())


def test_producer_previews_a_source_passage_pinned_at_a_semicolon(
    preview_passage: PreviewPassagePort,
) -> None:
    preview = preview_passage(
        PreviewPassageQuery(
            translation="Studio translation",
            reference="Example 1:1–4",
            text=WORKED_EXAMPLE,
            policy=SongBoundaryPolicy(
                PermittedEnding.SENTENCE_OR_SEMICOLON, require_verse_end=True
            ),
            pins=frozenset({8}),
        ),
    )

    assert preview == PassagePlanPreviewView(
        source=ScriptureRangeView("preview", 0, 21, "Example 1:1–4"),
        pins=frozenset({8}),
        legal_cuts=(
            SongBoundaryView(
                8,
                ScriptureWordView(
                    "river;", "Example 1:2", WordEndingView.SEMICOLON, True
                ),
                ScriptureWordView("then", "Example 1:3", WordEndingView.OTHER, False),
            ),
            SongBoundaryView(
                17,
                ScriptureWordView(
                    "listened.", "Example 1:3", WordEndingView.SENTENCE, True
                ),
                ScriptureWordView("Dr.", "Example 1:4", WordEndingView.OTHER, False),
            ),
        ),
        song_passages=(
            ScriptureRangeView("preview", 0, 8, "Example 1:1–2"),
            ScriptureRangeView("preview", 8, 21, "Example 1:3–4"),
        ),
        conflicts=(),
        verses=(
            VerseView("Example 1:1", "At dawn the singers gathered"),
            VerseView("Example 1:2", "beside the river;"),
            VerseView(
                "Example 1:3",
                "then the bells rang. The choir waited; everyone listened.",
            ),
            VerseView("Example 1:4", "Dr. Vale called, “Ready?”"),
        ),
    )


def test_producer_sees_a_conflicting_pin_and_can_keep_it_for_revision(
    preview_passage: PreviewPassagePort,
) -> None:
    preview = preview_passage(
        PreviewPassageQuery(
            translation="Studio translation",
            reference="Example 1:1–4",
            text=WORKED_EXAMPLE,
            policy=SongBoundaryPolicy(PermittedEnding.SENTENCE, require_verse_end=True),
            pins=frozenset({8}),
        ),
    )

    assert preview.pins == frozenset({8})
    assert preview.song_passages == ()
    assert preview.conflicts == (
        BoundaryConflictView(
            BoundaryConflictKindView.PIN,
            8,
            SongBoundaryView(
                8,
                ScriptureWordView(
                    "river;", "Example 1:2", WordEndingView.SEMICOLON, True
                ),
                ScriptureWordView("then", "Example 1:3", WordEndingView.OTHER, False),
            ),
            (
                SongBoundaryView(
                    17,
                    ScriptureWordView(
                        "listened.", "Example 1:3", WordEndingView.SENTENCE, True
                    ),
                    ScriptureWordView(
                        "Dr.", "Example 1:4", WordEndingView.OTHER, False
                    ),
                ),
            ),
        ),
    )


def test_producer_sees_an_illegal_source_endpoint_even_without_any_cuts(
    preview_passage: PreviewPassagePort,
) -> None:
    preview = preview_passage(
        PreviewPassageQuery(
            translation="Studio translation",
            reference="Example 1:1",
            text="1 At dawn the singers gathered",
            policy=SongBoundaryPolicy(PermittedEnding.SENTENCE),
        ),
    )

    assert preview.song_passages == ()
    (conflict,) = preview.conflicts
    assert (conflict.kind, conflict.position) == (
        BoundaryConflictKindView.SOURCE_END,
        5,
    )
    assert conflict.boundary.before.text == "gathered"
    assert conflict.legal_alternatives == ()


def test_producer_cannot_preview_an_unresolvable_passage(
    preview_passage: PreviewPassagePort,
) -> None:
    with pytest.raises(PassageNotFound, match=r"Titus 4.*was not found"):
        preview_passage(
            PreviewPassageQuery(
                translation="Studio translation",
                reference="Titus 4",
                text=WORKED_EXAMPLE,
                policy=SongBoundaryPolicy(PermittedEnding.ANY_WORD),
            ),
        )


def test_producer_previews_an_artists_proposed_cut_alongside_a_pin(
    preview_passage: PreviewPassagePort,
) -> None:
    preview = preview_passage(
        PreviewPassageQuery(
            translation="Studio translation",
            reference="Example 1:1–4",
            text=WORKED_EXAMPLE,
            policy=SongBoundaryPolicy(PermittedEnding.SENTENCE_OR_SEMICOLON),
            pins=frozenset({8}),
            cuts=frozenset({12}),
        ),
    )

    assert preview.conflicts == ()
    assert preview.song_passages == (
        ScriptureRangeView("preview", 0, 8, "Example 1:1–2"),
        ScriptureRangeView("preview", 8, 12, "Example 1:3 (words 1–4)"),
        ScriptureRangeView("preview", 12, 21, "Example 1:3 word 5–4"),
    )


def test_producer_can_see_conflicts_with_partial_or_missing_boundary_context(
    preview_passage: PreviewPassagePort,
) -> None:
    preview = preview_passage(
        PreviewPassageQuery(
            translation="Studio translation",
            reference="Example 1:1–4",
            text=WORKED_EXAMPLE,
            policy=SongBoundaryPolicy(PermittedEnding.SENTENCE, require_verse_end=True),
            cuts=frozenset({0, 21}),
        ),
    )

    assert preview.conflicts == (
        BoundaryConflictView(
            BoundaryConflictKindView.PROPOSED_CUT, 0, None, preview.legal_cuts
        ),
        BoundaryConflictView(
            BoundaryConflictKindView.PROPOSED_CUT,
            21,
            SongBoundaryView(
                21,
                ScriptureWordView(
                    "“Ready?”", "Example 1:4", WordEndingView.SENTENCE, True
                ),
                None,
            ),
            preview.legal_cuts,
        ),
    )
