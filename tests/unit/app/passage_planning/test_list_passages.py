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
    edition = BibleEdition("synthetic", (ScriptureWord("Sing", "1:1"),) * 2)
    plan = PassagePlan.create(
        edition,
        ScriptureRange("synthetic", 0, 2),
        "1:1",
        SongBoundaryPolicy(PermittedEnding.ANY_WORD),
        cuts=frozenset({1}),
    )

    class SavedPlans:
        def list_passages(
            self,
        ) -> tuple[tuple[PassagePlan, frozenset[ScriptureRange]], ...]:
            return ((plan, frozenset({ScriptureRange("synthetic", 1, 2)})),)

    assert plan.approval is not None
    assert ListPassages(SavedPlans())(ListPassagesQuery()) == ListPassagesView(
        (
            SavedPassageView(
                plan.plan_id,
                plan.approval.revision,
                "synthetic",
                "1:1",
                0,
                2,
                (
                    SavedSongPassageView(0, 1, False),
                    SavedSongPassageView(1, 2, True),
                ),
            ),
        )
    )
