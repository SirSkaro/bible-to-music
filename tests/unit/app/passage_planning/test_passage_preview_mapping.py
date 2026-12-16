import pytest

from bible_music.app.passage_planning.mapping.passage_preview import (
    to_passage_plan_preview_view,
)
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
from bible_music.domain.passage_plan import (
    BoundaryConflict,
    BoundaryConflictKind,
    PassagePlanPreview,
    ScriptureWord,
    SongBoundary,
    WordEnding,
)
from bible_music.domain.scripture import ScriptureRange

pytestmark = [pytest.mark.unit, pytest.mark.q1]


def test_passage_preview_projection_preserves_conflicts_and_word_context() -> None:
    words = (
        ScriptureWord("They", "1:3"),
        ScriptureWord("rang.", "1:3", WordEnding.SENTENCE, verse_end=True),
        ScriptureWord("Then", "1:4"),
        ScriptureWord("called,", "1:4"),
        ScriptureWord("“Ready?”", "1:4", WordEnding.SENTENCE, verse_end=True),
    )
    earlier = SongBoundary(
        2,
        words[1],
        words[2],
    )
    source_end = SongBoundary(4, words[3], words[4])
    later = SongBoundary(5, words[4], None)
    preview = PassagePlanPreview(
        source=ScriptureRange("synthetic", 0, 4),
        pins=frozenset({2}),
        cuts=frozenset({0}),
        legal_cuts=(earlier,),
        song_passages=(),
        conflicts=(
            BoundaryConflict(BoundaryConflictKind.PROPOSED_CUT, 0, None, (earlier,)),
            BoundaryConflict(
                BoundaryConflictKind.SOURCE_END, 4, source_end, (earlier, later)
            ),
        ),
    )

    earlier_view = SongBoundaryView(
        2,
        ScriptureWordView("rang.", "1:3", WordEndingView.SENTENCE, True),
        ScriptureWordView("Then", "1:4", WordEndingView.OTHER, False),
    )
    ready_view = ScriptureWordView("“Ready?”", "1:4", WordEndingView.SENTENCE, True)
    assert to_passage_plan_preview_view(preview, words) == PassagePlanPreviewView(
        source=ScriptureRangeView(
            "synthetic", 0, 4, "1:3–4 word 2", "They rang. Then called,"
        ),
        pins=frozenset({2}),
        cuts=frozenset({0}),
        legal_cuts=(earlier_view,),
        song_passages=(),
        conflicts=(
            BoundaryConflictView(
                BoundaryConflictKindView.PROPOSED_CUT, 0, None, (earlier_view,)
            ),
            BoundaryConflictView(
                BoundaryConflictKindView.SOURCE_END,
                4,
                SongBoundaryView(
                    4,
                    ScriptureWordView("called,", "1:4", WordEndingView.OTHER, False),
                    ready_view,
                ),
                (earlier_view, SongBoundaryView(5, ready_view, None)),
            ),
        ),
        verses=(VerseView("1:3", "They rang."), VerseView("1:4", "Then called,")),
    )


def test_each_previewed_song_shows_only_its_words_even_inside_a_verse() -> None:
    words = (
        ScriptureWord("They", "1:3"),
        ScriptureWord("rang.", "1:3", WordEnding.SENTENCE),
        ScriptureWord("Listen.", "1:3", WordEnding.SENTENCE),
        ScriptureWord("Again.", "1:3", WordEnding.SENTENCE, verse_end=True),
    )
    preview = PassagePlanPreview(
        ScriptureRange("studio", 0, 3),
        frozenset(),
        frozenset({2}),
        (SongBoundary(2, words[1], words[2]),),
        (ScriptureRange("studio", 0, 2), ScriptureRange("studio", 2, 3)),
        (),
    )

    view = to_passage_plan_preview_view(preview, words)

    assert view.source.text == "They rang. Listen."
    assert [song.text for song in view.song_passages] == ["They rang.", "Listen."]
