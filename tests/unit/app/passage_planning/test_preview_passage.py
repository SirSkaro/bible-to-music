from dataclasses import replace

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
    SourceEndpointAdviceView,
    VerseView,
    WordEndingView,
)
from bible_music.domain.passage_plan import PermittedEnding, SongBoundaryPolicy
from bible_music.domain.scripture_parsing import GreedyScriptureParser
from tests.unit.app.passage_planning.example import WORKED_EXAMPLE, InMemoryScripture

pytestmark = [pytest.mark.unit, pytest.mark.q2]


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
        source=ScriptureRangeView(
            "preview",
            0,
            21,
            "Example 1:1–4",
            "At dawn the singers gathered beside the river; then the bells rang. The choir waited; everyone listened. Dr. Vale called, “Ready?”",
        ),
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
            ScriptureRangeView(
                "preview",
                0,
                8,
                "Example 1:1–2",
                "At dawn the singers gathered beside the river;",
            ),
            ScriptureRangeView(
                "preview",
                8,
                21,
                "Example 1:3–4",
                "then the bells rang. The choir waited; everyone listened. Dr. Vale called, “Ready?”",
            ),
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
    assert preview.source_endpoint.advice is SourceEndpointAdviceView.REVISE_PASSAGE


def test_the_suggested_source_endpoint_leaves_a_requested_cut_inside_the_source(
    preview_passage: PreviewPassagePort,
) -> None:
    query = PreviewPassageQuery(
        translation="Studio translation",
        reference="Example 1:1a",
        text="1 Hold. Listen. Then sing. Wait.",
        policy=SongBoundaryPolicy(PermittedEnding.SENTENCE),
        pins=frozenset({2}),
        cuts=frozenset({2}),
        source_stop=3,
    )

    preview = preview_passage(query)

    assert preview.source_endpoint.advice is SourceEndpointAdviceView.CHOOSE_ENDPOINT
    assert [choice.position for choice in preview.source_endpoint.choices] == [3, 4]
    applied = preview_passage(replace(query, source_stop=4))
    assert applied.pins == frozenset({2})
    assert applied.conflicts == ()
    assert [song.stop for song in applied.song_passages] == [2, 4]


def test_applying_advice_refines_the_original_whole_verse_reference(
    preview_passage: PreviewPassagePort,
) -> None:
    query = PreviewPassageQuery(
        "Studio translation",
        "Example 1:1–2",
        "1 Sing. Then wait, 2 and listen,",
        SongBoundaryPolicy(PermittedEnding.SENTENCE),
    )

    preview = preview_passage(query)

    (choice,) = preview.source_endpoint.choices
    assert choice.before.text == "Sing."
    assert (
        preview_passage(replace(query, source_stop=choice.position)).source.reference
        == "Example 1:1a"
    )


def test_endpoint_advice_can_extend_past_the_first_legal_word_to_keep_a_cut(
    preview_passage: PreviewPassagePort,
) -> None:
    query = PreviewPassageQuery(
        translation="Studio translation",
        reference="Example 1:1A",
        text="1 Hold here. Sing. Then listen. Wait",
        policy=SongBoundaryPolicy(PermittedEnding.SENTENCE),
        cuts=frozenset({3}),
        source_stop=1,
    )

    preview = preview_passage(query)

    assert preview.source_endpoint.advice is SourceEndpointAdviceView.CHOOSE_ENDPOINT
    assert [choice.position for choice in preview.source_endpoint.choices] == [1, 5]
    applied = preview_passage(replace(query, source_stop=5))
    assert applied.conflicts == ()
    assert [song.stop for song in applied.song_passages] == [3, 5]


@pytest.mark.parametrize(
    ("reference", "text", "positions", "advice"),
    [
        (
            "Example 1:1a",
            "1 Sing.",
            (),
            SourceEndpointAdviceView.REVISE_PARTIAL_REFERENCE,
        ),
        (
            "Example 1:1a",
            "1 Sing. Then wait,",
            (1, 2),
            SourceEndpointAdviceView.SELECT_LAST_WORD,
        ),
        (
            "Example 1:1–2a",
            "1 Sing. 2 Then wait here,",
            (2, 3),
            SourceEndpointAdviceView.SELECT_LAST_WORD,
        ),
        (
            "Example 1:1–2a",
            "1 Sing again. 2 Then wait here,",
            (3, 4),
            SourceEndpointAdviceView.SELECT_LAST_WORD,
        ),
    ],
    ids=["one-word-verse", "one-verse", "one-word-prefix", "multiword-prefix"],
)
def test_preview_waits_for_a_partial_endpoint_in_the_final_verse(
    preview_passage: PreviewPassagePort,
    reference: str,
    text: str,
    positions: tuple[int, ...],
    advice: SourceEndpointAdviceView,
) -> None:
    preview = preview_passage(
        PreviewPassageQuery(
            "Studio translation",
            reference,
            text,
            SongBoundaryPolicy(PermittedEnding.SENTENCE),
        )
    )

    assert preview.source_endpoint.needs_selection
    assert preview.source_endpoint.advice is advice
    assert (
        tuple(choice.position for choice in preview.source_endpoint.choices)
        == positions
    )
    assert preview.song_passages == ()
    assert preview.conflicts == ()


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
        ScriptureRangeView(
            "preview",
            0,
            8,
            "Example 1:1–2",
            "At dawn the singers gathered beside the river;",
        ),
        ScriptureRangeView(
            "preview", 8, 12, "Example 1:3 (words 1–4)", "then the bells rang."
        ),
        ScriptureRangeView(
            "preview",
            12,
            21,
            "Example 1:3 word 5–4",
            "The choir waited; everyone listened. Dr. Vale called, “Ready?”",
        ),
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
