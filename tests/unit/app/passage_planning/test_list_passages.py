import pytest

from bible_music.app.passage_planning.list_passages import ListPassages
from bible_music.app.passage_planning.queries import ListPassagesQuery
from bible_music.app.passage_planning.views import (
    ListPassagesView,
    SavedPassageView,
    SavedSongPassageView,
)
from bible_music.domain.passage_plan import (
    BibleEdition,
    PassagePlan,
    PermittedEnding,
    ScriptureWord,
    SongBoundaryPolicy,
)
from bible_music.domain.scripture import ScriptureRange

pytestmark = [pytest.mark.unit, pytest.mark.q2]


def test_producer_browses_saved_passages_with_their_song_passage_progress() -> None:
    edition = BibleEdition(
        "synthetic",
        (
            ScriptureWord("Now", "1:1"),
            ScriptureWord("listen", "1:1"),
            ScriptureWord("carefully.", "1:1", verse_end=True),
            ScriptureWord("Sing", "1:2"),
            ScriptureWord("again.", "1:2", verse_end=True),
        ),
    )
    plan = PassagePlan.create(
        edition,
        ScriptureRange("synthetic", 3, 5),
        "1:2",
        SongBoundaryPolicy(PermittedEnding.ANY_WORD),
        cuts=frozenset({4}),
        translation="Studio translation",
        pasted_text="2 Sing again.",
    )

    class SavedPlans:
        def list_passages(
            self,
        ) -> tuple[tuple[PassagePlan, frozenset[ScriptureRange]], ...]:
            return ((plan, frozenset({ScriptureRange("synthetic", 4, 5)})),)

    assert plan.approval is not None
    assert ListPassages(SavedPlans())(ListPassagesQuery()) == ListPassagesView(
        (
            SavedPassageView(
                plan.plan_id,
                plan.approval.revision,
                "synthetic",
                "1:2",
                "Studio translation",
                3,
                5,
                (
                    SavedSongPassageView(3, 4, False, "1:2 (words 1–1)", "Sing"),
                    SavedSongPassageView(4, 5, True, "1:2 (words 2–2)", "again."),
                ),
            ),
        )
    )
