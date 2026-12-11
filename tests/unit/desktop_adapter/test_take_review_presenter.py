from copy import replace
from dataclasses import FrozenInstanceError
from unittest.mock import Mock

import pytest

from bible_music.desktop_adapter.take_review_gateway_contract import (
    ArrangementPlacement,
    AudioLoad,
    AudioPlayback,
    AuditionAudio,
    AuditionWindow,
    Finding,
    OpenedReview,
    OpenedTake,
    RegisteredTake,
    ReviewSummary,
    SavedReview,
    SongPassageTakes,
    TakeReviewGateway,
)
from bible_music.desktop_adapter.take_review_presenter import (
    TakeReviewPresenter,
    TakeReviewVm,
)

pytestmark = [pytest.mark.unit, pytest.mark.q2]


def test_producer_sees_saved_review_evidence_when_its_audio_is_unavailable() -> None:
    gateway = Mock(spec_set=TakeReviewGateway)
    gateway.listener_available.return_value = False
    presenter = TakeReviewPresenter(gateway, Mock())
    views: list[TakeReviewVm] = []
    presenter.vm.subscribe(views.append)

    assert views[-1].idle
    presenter.saved_id_edited(" review-1 ")
    presenter.open_saved_review()

    assert not views[-1].idle
    assert views[-1].status == "Opening saved review…"
    review_id, cached_audio, complete, _ = gateway.open_saved_review.call_args.args
    assert review_id == "review-1"
    assert cached_audio is None
    opened = OpenedReview(
        SavedReview(
            "review-1",
            "take-1",
            "audio-2",
            "arrangement",
            "1",
            "Recorded listener",
            "full_mix",
            "omission",
            (Finding(("joy",), (0,), None),),
            ("with",),
        ),
        AudioLoad(None, "WAV unavailable."),
    )
    complete(opened)

    assert views[-1].idle
    assert views[-1].status == "Saved review opened. WAV unavailable."
    assert "Audio revision: audio-2" in views[-1].evidence
    assert "Missing word: joy" in views[-1].evidence
    assert not views[-1].play_take_enabled
    assert not views[-1].export_enabled

    late_subscriber: list[TakeReviewVm] = []
    presenter.vm.subscribe(late_subscriber.append)
    assert late_subscriber == [views[-1]]


@pytest.mark.parametrize("unopened_id", ["another-take", "unopened-take"])
def test_review_requires_opening_the_entered_take(unopened_id: str) -> None:
    gateway = Mock(spec_set=TakeReviewGateway)
    gateway.listener_available.return_value = True
    presenter = TakeReviewPresenter(gateway, Mock())
    views: list[TakeReviewVm] = []
    presenter.vm.subscribe(views.append)
    presenter.take_id_edited("take-1")
    presenter.open_take()
    gateway.open_take.call_args.args[2](
        OpenedTake(
            RegisteredTake("take-1", "audio-1", "arrangement", "1", ()),
            (),
            AudioLoad(None),
        )
    )

    presenter.take_id_edited(unopened_id)
    assert not views[-1].review_selected_enabled
    presenter.review_selected_take()
    gateway.review_take.assert_not_called()

    presenter.take_id_edited("-".join(("take", "1")))
    assert views[-1].review_selected_enabled


def test_blank_take_id_prompts_for_an_identity() -> None:
    gateway = Mock(spec_set=TakeReviewGateway)
    gateway.listener_available.return_value = False
    presenter = TakeReviewPresenter(gateway, Mock())
    views: list[TakeReviewVm] = []
    presenter.vm.subscribe(views.append)
    presenter.take_id_edited(" ")

    presenter.open_take()

    assert views[-1].status == "Enter a take ID."
    gateway.open_take.assert_not_called()


def test_blank_saved_review_id_prompts_for_an_identity() -> None:
    gateway = Mock(spec_set=TakeReviewGateway)
    gateway.listener_available.return_value = False
    presenter = TakeReviewPresenter(gateway, Mock())
    views: list[TakeReviewVm] = []
    presenter.vm.subscribe(views.append)
    presenter.saved_id_edited(" ")

    presenter.open_saved_review()

    assert views[-1].status == "Enter a saved review ID."
    gateway.open_saved_review.assert_not_called()


def test_window_can_read_the_next_snapshot_after_a_failed_review() -> None:
    gateway = Mock(spec_set=TakeReviewGateway)
    gateway.listener_available.return_value = False
    presenter = TakeReviewPresenter(gateway, Mock())
    views: list[TakeReviewVm] = []
    presenter.vm.subscribe(views.append)
    presenter.saved_id_edited("review-1")
    presenter.open_saved_review()

    gateway.open_saved_review.call_args.args[3]("Could not read review.")

    assert views[-1].idle
    assert views[-1].status == "Could not read review."
    presenter.open_saved_review()
    assert gateway.open_saved_review.call_count == 2
    assert views[-1].status == "Opening saved review…"
    assert not views[-1].idle


def test_a_review_retry_keeps_the_window_open_after_a_failed_close() -> None:
    gateway = Mock(spec_set=TakeReviewGateway)
    gateway.listener_available.return_value = False
    presenter = TakeReviewPresenter(gateway, Mock())
    views: list[TakeReviewVm] = []
    presenter.vm.subscribe(views.append)
    presenter.saved_id_edited("review-1")
    presenter.open_saved_review()
    presenter.browse()
    gateway.browse_takes.assert_not_called()
    assert not presenter.request_close()

    gateway.open_saved_review.call_args.args[3]("Could not read review.")
    presenter.open_saved_review()
    gateway.open_saved_review.call_args.args[2](
        OpenedReview(_saved_review(), AudioLoad(None))
    )

    assert views[-1].idle
    assert not views[-1].closed
    assert views[-1].status == "Saved review opened."
    assert presenter.request_close()


def test_close_waits_for_the_active_operation_then_allows_the_window_to_close() -> None:
    gateway = Mock(spec_set=TakeReviewGateway)
    playback = Mock(spec_set=AudioPlayback)
    presenter = TakeReviewPresenter(gateway, playback)
    views: list[TakeReviewVm] = []
    presenter.vm.subscribe(views.append)
    presenter.browse()

    assert not presenter.request_close()
    assert not views[-1].closed
    assert views[-1].status == "Finishing the current operation before closing…"

    gateway.browse_takes.call_args.args[0](())

    assert views[-1].closed
    playback.stop.reset_mock()
    assert presenter.request_close()
    playback.stop.assert_not_called()


def test_export_requires_audio_for_the_open_review() -> None:
    gateway = Mock(spec_set=TakeReviewGateway)
    gateway.listener_available.return_value = False
    presenter = TakeReviewPresenter(gateway, Mock())
    choose_destination = Mock(return_value="take.wav")

    presenter.export_wav(choose_destination)
    presenter.saved_id_edited("review-1")
    presenter.open_saved_review()
    presenter.export_wav(choose_destination)
    gateway.open_saved_review.call_args.args[2](
        OpenedReview(_saved_review(), AudioLoad(None))
    )
    presenter.export_wav(choose_destination)

    choose_destination.assert_not_called()
    gateway.export_wav.assert_not_called()


def test_audition_plays_the_first_finding_of_the_open_review() -> None:
    gateway = Mock(spec_set=TakeReviewGateway)
    playback = Mock(spec_set=AudioPlayback)
    presenter = TakeReviewPresenter(gateway, playback)
    presenter.saved_id_edited("review-1")
    presenter.open_saved_review()
    first = AuditionWindow(20, 50, "inferred")
    last = AuditionWindow(100, 200, "precise")
    findings = (Finding(("joy",), (0,), first), Finding(("peace",), (1,), last))
    gateway.open_saved_review.call_args.args[2](
        OpenedReview(
            _saved_review(findings),
            AudioLoad(AuditionAudio("take-1", "audio-2", b"verified WAV")),
        )
    )

    presenter.play_finding()

    playback.play.assert_called_once_with(b"verified WAV", first)


def test_untimed_extra_lyrics_remain_visible_during_audition() -> None:
    gateway = Mock(spec_set=TakeReviewGateway)
    playback = Mock(spec_set=AudioPlayback)
    presenter = TakeReviewPresenter(gateway, playback)
    views: list[TakeReviewVm] = []
    presenter.vm.subscribe(views.append)
    presenter.saved_id_edited("review-1")
    presenter.open_saved_review()

    window = AuditionWindow(20, 50, "approximate")
    findings = (
        Finding(("joy",), (0,), window, observed_words=("peace",)),
        Finding(
            (), (), None, observed_words=("lift", "your", "voice"), voices=("backing",)
        ),
    )
    gateway.open_saved_review.call_args.args[2](
        OpenedReview(
            replace(_saved_review(findings), outcome="lyric_differences"),
            AudioLoad(AuditionAudio("take-1", "audio-2", b"verified WAV")),
        )
    )

    assert views[-1].findings == (
        "Substituted lyrics · joy → peace · placement 1",
        "Extra lyrics · lift your voice",
    )
    assert "Outcome: Lyric differences" in views[-1].evidence
    assert "Expected lyrics: joy" in views[-1].evidence
    assert "Heard lyrics: peace" in views[-1].evidence
    assert "Arrangement placement: 1" in views[-1].evidence
    presenter.play_finding()
    playback.play.assert_called_once_with(b"verified WAV", window)

    presenter.select_finding(1)
    assert "Extra lyrics" in views[-1].evidence.splitlines()
    assert "Expected lyrics: None" in views[-1].evidence
    assert "Heard lyrics: lift your voice" in views[-1].evidence
    assert "Vocal part: backing" in views[-1].evidence
    assert "Audition window: timing unavailable" in views[-1].evidence
    assert "Arrangement placement:" not in views[-1].evidence
    assert not views[-1].play_finding_enabled
    assert views[-1].play_take_enabled


@pytest.mark.parametrize(
    ("voices", "label", "parts_line"),
    [
        ((), "Unresolved lyric difference", ()),
        (("lead",), "Unresolved lyric difference", ("Vocal part: lead",)),
        (
            ("lead", "backing"),
            "Vocal attribution unclear",
            ("Possible vocal parts: lead, backing",),
        ),
    ],
)
def test_unresolved_lyrics_show_the_region_without_selecting_an_occurrence(
    voices: tuple[str, ...], label: str, parts_line: tuple[str, ...]
) -> None:
    gateway = Mock(spec_set=TakeReviewGateway)
    presenter = TakeReviewPresenter(gateway, Mock(spec_set=AudioPlayback))
    views: list[TakeReviewVm] = []
    presenter.vm.subscribe(views.append)
    presenter.saved_id_edited("review-1")
    presenter.open_saved_review()

    unresolved = Finding(
        ("joy", "joy"), (4, 5), None, ("joy",), unresolved=True, voices=voices
    )
    gateway.open_saved_review.call_args.args[2](
        OpenedReview(
            replace(_saved_review((unresolved,)), outcome="inconclusive"),
            AudioLoad(AuditionAudio("take-1", "audio-2", b"verified WAV")),
        )
    )

    assert views[-1].findings == (f"{label} · joy joy",)
    assert views[-1].evidence.splitlines()[: 5 + len(parts_line)] == [
        "Outcome: Inconclusive",
        label,
        "Expected lyrics: joy joy",
        "Heard lyrics: joy",
        *parts_line,
        "Audition window: timing unavailable",
    ]
    assert not views[-1].play_finding_enabled
    assert views[-1].play_take_enabled


def test_audition_ignores_stale_selection_and_has_no_window_for_an_untimed_finding() -> (
    None
):
    gateway = Mock(spec_set=TakeReviewGateway)
    playback = Mock(spec_set=AudioPlayback)
    presenter = TakeReviewPresenter(gateway, playback)
    views: list[TakeReviewVm] = []
    presenter.vm.subscribe(views.append)

    presenter.play_finding()
    presenter.saved_id_edited("review-1")
    presenter.open_saved_review()
    findings = (
        Finding(("joy",), (0,), AuditionWindow(20, 50, "inferred")),
        Finding(("peace",), (1,), None),
    )
    gateway.open_saved_review.call_args.args[2](
        OpenedReview(
            _saved_review(findings),
            AudioLoad(AuditionAudio("take-1", "audio-2", b"verified WAV")),
        )
    )

    presenter.select_finding(-1)
    assert views[-1].finding_index == 0
    presenter.select_finding(2)
    assert views[-1].finding_index == 0

    presenter.browse()
    presenter.select_finding(1)
    assert views[-1].finding_index == 0
    assert not views[-1].play_finding_enabled
    gateway.browse_takes.call_args.args[0](())

    presenter.select_finding(1)
    assert views[-1].finding_index == 1
    assert "Audition window: timing unavailable" in views[-1].evidence
    assert not views[-1].play_finding_enabled
    assert views[-1].play_take_enabled
    presenter.play_finding()

    playback.play.assert_not_called()


def test_play_requests_wait_for_available_audition_audio() -> None:
    gateway = Mock(spec_set=TakeReviewGateway)
    playback = Mock(spec_set=AudioPlayback)
    presenter = TakeReviewPresenter(gateway, playback)
    presenter.play_take()
    presenter.saved_id_edited("review-1")
    presenter.open_saved_review()
    gateway.open_saved_review.call_args.args[2](
        OpenedReview(
            _saved_review(),
            AudioLoad(AuditionAudio("take-1", "audio-2", b"verified WAV")),
        )
    )

    presenter.browse()
    presenter.play_take()

    playback.play.assert_not_called()


def test_the_opened_take_shows_the_arranged_echo_and_overlap() -> None:
    gateway = Mock(spec_set=TakeReviewGateway)
    presenter = TakeReviewPresenter(gateway, Mock(spec_set=AudioPlayback))
    views: list[TakeReviewVm] = []
    presenter.vm.subscribe(views.append)
    presenter.take_id_edited("take-1")
    presenter.open_take()
    placements = (
        ArrangementPlacement("Intro", "lead", ("sing",), False),
        ArrangementPlacement("Verse", "lead", ("hold", "fast"), False),
        ArrangementPlacement(
            "Verse", "backing", ("hold",), False, echo_of=1, overlaps_with=1
        ),
        ArrangementPlacement("Chorus", "lead", ("hold", "fast"), True),
    )
    gateway.open_take.call_args.args[2](
        OpenedTake(
            RegisteredTake("take-1", "audio-1", "arrangement", "1", placements),
            (),
            AudioLoad(None),
        )
    )

    assert views[-1].arrangement.splitlines() == [
        "Intro · lead: sing",
        "Verse · lead: hold fast",
        "Verse · backing (echo of placement 2) (overlaps lead): hold",
        "Chorus · lead (repeat): hold fast",
    ]


def test_screen_snapshots_are_immutable() -> None:
    gateway = Mock(spec_set=TakeReviewGateway)
    gateway.listener_available.return_value = True
    presenter = TakeReviewPresenter(gateway, Mock())
    views: list[TakeReviewVm] = []
    presenter.vm.subscribe(views.append)
    presenter.browse()
    gateway.browse_takes.call_args.args[0](
        (SongPassageTakes("plan-1", "1", "edition", 0, 8, ("take-1",)),)
    )
    presenter.select_browsed_take("take-1")
    presenter.open_browsed_take()
    gateway.open_take.call_args.args[2](
        OpenedTake(
            RegisteredTake("take-1", "audio-1", "arrangement", "1", ()),
            (
                ReviewSummary(
                    "review-1",
                    "Recorded listener",
                    "full_mix",
                    "match",
                    "2026-01-01T12:30:00.000000+00:00",
                ),
            ),
            AudioLoad(None),
        )
    )

    current = views[-1]
    with pytest.raises(FrozenInstanceError):
        current.status = "Another status"
    with pytest.raises(FrozenInstanceError):
        current.catalog[0].label = "Another passage"
    with pytest.raises(FrozenInstanceError):
        current.history[0].label = "Another review"


def _saved_review(findings: tuple[Finding, ...] = ()) -> SavedReview:
    return SavedReview(
        "review-1",
        "take-1",
        "audio-2",
        "arrangement",
        "1",
        "Recorded listener",
        "full_mix",
        "omission",
        findings,
        ("with",),
    )
