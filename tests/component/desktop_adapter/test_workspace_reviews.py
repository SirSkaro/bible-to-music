"""Opening a workspace and receiving recordings both wake the local listener."""

from collections.abc import Callable
from threading import Event, get_ident
from unittest.mock import Mock

import pytest

from bible_music.app.take_review.commands import ResumeAutomaticReviewCommand
from bible_music.app.take_review.queries import ListPendingReviewsQuery
from bible_music.app.take_review.views import (
    AutomaticReviewView,
    EvidenceSourceView,
    PendingReviewsView,
    ReviewOutcomeView,
    SavedTakeReviewSummaryView,
)
from bible_music.app.views import TakeAudioReferenceView
from bible_music.desktop_adapter.take_review_gateway_contract import (
    AudioRevisionReference,
    ReviewSummary,
)
from bible_music.desktop_adapter.workspace_reviews import WorkspaceReviews
from bible_music.domain.take import AudioRevisionRef

pytestmark = [pytest.mark.component, pytest.mark.q1]
type Wait = Callable[[Callable[[], bool]], bool]


def test_one_local_listen_at_a_time_and_a_delivery_during_inference_is_seen(
    qt_wait: Wait,
) -> None:
    first = TakeAudioReferenceView("one", "original")
    later = TakeAudioReferenceView("two", "original")
    pending = Mock(
        side_effect=[PendingReviewsView((first,)), PendingReviewsView((later,))]
    )
    ui = get_ident()
    started, release = Event(), Event()
    calls: list[ResumeAutomaticReviewCommand] = []

    def listen(command: ResumeAutomaticReviewCommand) -> AutomaticReviewView:
        assert get_ident() != ui
        calls.append(command)
        started.set()
        assert release.wait(5)
        return AutomaticReviewView(None)

    workspace = WorkspaceReviews(pending, listen)
    statuses: list[str] = []
    workspace.status.connect(statuses.append)
    try:
        workspace.wake()
        assert qt_wait(started.is_set)
        workspace.wake()
        workspace.wake()
        pending.assert_called_once_with(ListPendingReviewsQuery())
        assert len(calls) == 1
    finally:
        release.set()
    # A stale completion clears the listening status. After the coalesced scan,
    # the worker must go idle even without a close request to stop it.
    assert qt_wait(lambda: statuses.count("") == 2)
    assert workspace.request_close()
    assert pending.call_count == 2
    assert calls == [
        ResumeAutomaticReviewCommand(AudioRevisionRef(name, "original"))
        for name in ("one", "two")
    ]


def test_failed_local_model_pauses_that_original_until_reopening(qt_wait: Wait) -> None:
    original = TakeAudioReferenceView("one", "original")
    pending = Mock(return_value=PendingReviewsView((original,)))
    summary = SavedTakeReviewSummaryView(
        "review",
        "Local",
        EvidenceSourceView.FULL_MIX,
        ReviewOutcomeView.MATCH,
        "2026-12-01T10:20:30+00:00",
    )
    resume = Mock(
        side_effect=[ValueError("Missing checkpoint"), AutomaticReviewView(summary)]
    )
    workspace = WorkspaceReviews(pending, resume)
    messages: list[str] = []
    workspace.status.connect(messages.append)
    workspace.wake()
    assert qt_wait(lambda: any("Missing checkpoint" in message for message in messages))
    assert messages[0] == "Listening locally to take one…"
    assert "Reopen to retry" in messages[-1]
    workspace.wake()
    assert qt_wait(lambda: pending.call_count == 2)
    assert qt_wait(workspace.request_close)
    resume.assert_called_once()
    saved: list[tuple[AudioRevisionReference, ReviewSummary]] = []
    reopened = WorkspaceReviews(pending, resume)
    reopened.status.connect(messages.append)
    reopened.saved.connect(lambda ref, result: saved.append((ref, result)))
    reopened.wake()
    assert qt_wait(lambda: bool(saved))
    assert messages[-1] == "Blind review saved for take one."
    assert saved == [
        (
            AudioRevisionReference("one", "original"),
            ReviewSummary(
                "review", "Local", "full_mix", "match", "2026-12-01T10:20:30+00:00"
            ),
        )
    ]
    assert reopened.request_close()


def test_no_listener_leaves_the_request_for_a_later_session(qt_wait: Wait) -> None:
    pending = Mock(
        return_value=PendingReviewsView((TakeAudioReferenceView("one", "original"),))
    )
    workspace = WorkspaceReviews(pending, None)
    messages: list[str] = []
    workspace.status.connect(messages.append)
    workspace.wake()
    assert qt_wait(lambda: bool(messages))
    assert messages == ["Blind review pending. Reopen with a local listener."]
    assert workspace.request_close()
    workspace.wake()
    pending.assert_called_once()


def test_close_finishes_only_the_active_listen_and_discards_queued_wakes(
    qt_wait: Wait,
) -> None:
    pending = Mock(
        return_value=PendingReviewsView(
            tuple(TakeAudioReferenceView(name, "original") for name in ("one", "two"))
        )
    )
    release = Event()

    def hold(command: ResumeAutomaticReviewCommand) -> AutomaticReviewView:
        assert release.wait(5)
        return AutomaticReviewView(None)

    resume = Mock(side_effect=hold)
    workspace = WorkspaceReviews(pending, resume)
    drained: list[bool] = []
    workspace.drained.connect(lambda: drained.append(True))
    workspace.wake()
    try:
        assert qt_wait(lambda: resume.called)
        workspace.wake()
        assert not workspace.request_close()
    finally:
        release.set()
    assert qt_wait(lambda: bool(drained))
    assert workspace.request_close()
    pending.assert_called_once()
    resume.assert_called_once_with(
        ResumeAutomaticReviewCommand(AudioRevisionRef("one", "original"))
    )
