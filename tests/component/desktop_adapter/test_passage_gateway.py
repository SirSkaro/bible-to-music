from collections.abc import Callable
from unittest.mock import Mock

import pytest
from PySide6.QtCore import QThread

from bible_music.app.passage_planning.commands import SavePassageCommand
from bible_music.app.passage_planning.errors import BoundaryArtistUnavailable
from bible_music.app.passage_planning.queries import ProposeSongBoundariesQuery
from bible_music.app.passage_planning.views import (
    BoundaryConflictKindView,
    BoundaryConflictView,
    PassagePlanPreviewView,
    ScriptureRangeView,
    VerseView,
)
from bible_music.desktop_adapter.passage_gateway import QtPassageGateway
from bible_music.desktop_adapter.passage_presenter import (
    Ending,
    PassageChoices,
    PassagePreview,
    Source,
)
from bible_music.domain.passage_plan import PermittedEnding, SongBoundaryPolicy

pytestmark = [pytest.mark.component, pytest.mark.q1]

SOURCE = Source("Studio", "Example 1:1", "1 Listen. We sing. Again.", Ending.ANY_WORD)
CHOICES = PassageChoices(SOURCE, pins=frozenset({1}), source_stop=3)


def test_proposal_runs_on_a_worker_and_shows_the_actual_song_text_on_the_gui_thread(
    qt_wait: Callable[[Callable[[], bool]], bool],
) -> None:
    requests: list[tuple[bool, ProposeSongBoundariesQuery]] = []
    results: list[tuple[bool, PassagePreview]] = []
    errors: list[str] = []

    def propose(query: ProposeSongBoundariesQuery) -> PassagePlanPreviewView:
        requests.append((QThread.isMainThread(), query))
        return PassagePlanPreviewView(
            ScriptureRangeView("preview", 0, 3, "Example 1:1a", "Listen. We sing."),
            frozenset({1}),
            (),
            (
                ScriptureRangeView("preview", 0, 1, "Example 1:1 (word 1)", "Listen."),
                ScriptureRangeView("preview", 1, 2, "Example 1:1 (word 2)", "We"),
                ScriptureRangeView("preview", 2, 3, "Example 1:1 (word 3)", "sing."),
            ),
            (),
            (VerseView("Example 1:1", "Listen. We sing."),),
            cuts=frozenset({2}),
        )

    gateway = QtPassageGateway(Mock(), propose, Mock())
    gateway.propose(
        CHOICES,
        lambda result: results.append((QThread.isMainThread(), result)),
        errors.append,
    )
    assert qt_wait(lambda: bool(results or errors))
    assert not errors
    assert requests == [
        (
            False,
            ProposeSongBoundariesQuery(
                "Studio",
                "Example 1:1",
                "1 Listen. We sing. Again.",
                SongBoundaryPolicy(PermittedEnding.ANY_WORD),
                frozenset({1}),
                3,
            ),
        )
    ]
    ((on_gui, result),) = results
    assert on_gui
    assert result.cuts == {2} and result.valid
    assert (
        "Song 1 · Example 1:1 (word 1) · Producer pinned\nListen." in result.description
    )
    assert "Song 2 · Example 1:1 (word 2) · Artist proposed\nWe" in result.description
    assert (
        "Song 3 · Example 1:1 (word 3) · Source endpoint\nsing." in result.description
    )
    assert "Again." not in result.description


def test_an_illegal_proposal_is_visible_for_removal_even_without_word_context(
    qt_wait: Callable[[Callable[[], bool]], bool],
) -> None:
    propose = Mock(
        return_value=PassagePlanPreviewView(
            ScriptureRangeView("preview", 0, 3, "Example 1:1a", "Listen. We sing."),
            frozenset(),
            (),
            (),
            (
                BoundaryConflictView(
                    BoundaryConflictKindView.PROPOSED_CUT, 22, None, ()
                ),
            ),
            (VerseView("Example 1:1", "Listen. We sing."),),
            cuts=frozenset({22}),
        )
    )
    results: list[PassagePreview] = []
    gateway = QtPassageGateway(Mock(), propose, Mock())
    gateway.propose(PassageChoices(SOURCE), results.append, pytest.fail)
    assert qt_wait(lambda: bool(results))
    (result,) = results
    assert not result.valid
    assert "Artist proposed" in result.description and "word 22" in result.description
    assert "No legal alternatives" in result.description
    assert [cut.position for cut in result.boundaries] == [22]


def test_an_unavailable_artist_reports_the_failure_without_returning_a_preview(
    qt_wait: Callable[[Callable[[], bool]], bool],
) -> None:
    failures: list[str] = []
    previews: list[PassagePreview] = []
    propose = Mock(side_effect=BoundaryArtistUnavailable("Artist unavailable."))
    gateway = QtPassageGateway(Mock(), propose, Mock())

    gateway.propose(CHOICES, previews.append, failures.append)

    assert qt_wait(lambda: bool(previews or failures))
    assert not previews
    assert failures == ["Artist unavailable."]


def test_saving_uses_the_inspected_positions_without_asking_the_artist_again(
    qt_wait: Callable[[Callable[[], bool]], bool],
) -> None:
    propose, save, saved = Mock(), Mock(), Mock()
    errors: list[str] = []
    gateway = QtPassageGateway(Mock(), propose, save)
    choices = PassageChoices(SOURCE, frozenset({1}), frozenset({2}), 3)

    gateway.save(choices, saved, errors.append)

    assert qt_wait(lambda: saved.called or bool(errors))
    assert not errors
    propose.assert_not_called()
    save.assert_called_once_with(
        SavePassageCommand(
            "Studio",
            "Example 1:1",
            "1 Listen. We sing. Again.",
            SongBoundaryPolicy(PermittedEnding.ANY_WORD),
            pins=frozenset({1}),
            cuts=frozenset({2}),
            source_stop=3,
        )
    )
    saved.assert_called_once_with(save.return_value)
