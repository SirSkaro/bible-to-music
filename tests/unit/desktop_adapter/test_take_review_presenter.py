from copy import replace
from dataclasses import FrozenInstanceError
from unittest.mock import Mock

import pytest

from bible_music.desktop_adapter.take_review_gateway_contract import (
    ArrangementPlacement,
    AudioLoad,
    AudioPlayback,
    AudioRevision,
    AuditionAudio,
    AuditionWindow,
    CriterionAssessment,
    Finding,
    KeeperGateway,
    OpenedReview,
    OpenedTake,
    PlacementOrigin,
    RegisteredTake,
    ReviewSummary,
    SavedReview,
    Screening,
    SongPassageReference,
    SongPassageTakes,
    TakeReviewGateway,
)
from bible_music.desktop_adapter.take_review_presenter import (
    TakeReviewPresenter,
    TakeReviewVm,
)

pytestmark = [pytest.mark.unit, pytest.mark.q2]
PASSAGE = SongPassageReference("plan", "1", "studio", 0, 2)


def _presenter(
    gateway: TakeReviewGateway, playback: AudioPlayback
) -> TakeReviewPresenter:
    keepers = Mock(spec_set=KeeperGateway, keepers_available=Mock(return_value=False))
    return TakeReviewPresenter(gateway, playback, keeper_gateway=keepers)


def test_producer_sees_saved_review_evidence_when_its_audio_is_unavailable() -> None:
    gateway = Mock(spec_set=TakeReviewGateway)
    gateway.listener_available.return_value = False
    presenter = _presenter(gateway, Mock())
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
            (Finding(("joy",), (0,), None, "Check the lead."),),
            ("with",),
            Screening(
                "Word for word",
                "4",
                (
                    CriterionAssessment(
                        "Transcript", "differs", "One apparent omission."
                    ),
                    CriterionAssessment("Pronunciation", "unassessed", "Needs audio."),
                ),
            ),
        ),
        AudioLoad(None, "WAV unavailable."),
    )
    complete(opened)

    assert views[-1].idle
    assert views[-1].status == "Saved review opened. WAV unavailable."
    assert "Audio revision: audio-2" in views[-1].evidence
    assert "Missing word: joy" in views[-1].evidence
    assert "Check the lead." in views[-1].evidence
    assert "Current rubric · Word for word · revision 4" in views[-1].evidence
    assert "Screening leaves eligibility and ranking open." in views[-1].evidence
    assert "Transcript · Differs · One apparent omission." in views[-1].evidence
    assert "Pronunciation · Unassessed · Needs audio." in views[-1].evidence
    assert not views[-1].play_take_enabled
    assert not views[-1].export_enabled

    late_subscriber: list[TakeReviewVm] = []
    presenter.vm.subscribe(late_subscriber.append)
    assert late_subscriber == [views[-1]]


class Audition:
    def __init__(self, *, listener_available: bool = False) -> None:
        self.gateway = Mock(spec_set=TakeReviewGateway)
        self.gateway.listener_available.return_value = listener_available
        self.playback = Mock(spec_set=AudioPlayback)
        self.presenter = _presenter(self.gateway, self.playback)
        self.views: list[TakeReviewVm] = []
        self.presenter.vm.subscribe(self.views.append)

    @property
    def view(self) -> TakeReviewVm:
        return self.views[-1]

    def open(self, take: RegisteredTake, audio: AuditionAudio | None = None) -> None:
        self.presenter.take_id_edited(take.take_id)
        self.presenter.open_take()
        _, _, opened, _ = self.gateway.open_take.call_args.args
        opened(OpenedTake(take, (), AudioLoad(audio)))


@pytest.fixture
def original_take() -> RegisteredTake:
    take_id = "take-1"
    original = AudioRevision(f"{take_id}-original", None, (), None)
    return RegisteredTake(
        take_id, original.revision, "arrangement", "1", (), PASSAGE, (original,)
    )


@pytest.fixture
def take_with_repairs(original_take: RegisteredTake) -> RegisteredTake:
    parent = original_take.audio_revision
    return replace(
        original_take,
        audio_revisions=(
            *original_take.audio_revisions,
            AudioRevision("take-1-edited-verse", parent, (800, 2200), 3000),
            AudioRevision("take-1-whole-mix", parent, (), 3000),
        ),
    )


@pytest.fixture
def audition(take_with_repairs: RegisteredTake) -> Audition:
    session = Audition()
    session.open(
        take_with_repairs, AuditionAudio("take-1", "take-1-original", b"original WAV")
    )
    return session


def test_correcting_the_entered_take_id_restores_review_of_the_open_take(
    original_take: RegisteredTake,
) -> None:
    session = Audition(listener_available=True)
    session.open(original_take)
    session.presenter.take_id_edited("take-12")
    assert not session.view.review_selected_enabled
    session.presenter.review_selected_take()
    session.gateway.review_take.assert_not_called()

    session.presenter.take_id_edited(session.view.take_id.removesuffix("2"))
    assert session.view.review_selected_enabled


def test_blank_take_id_prompts_for_an_identity() -> None:
    session = Audition()
    session.presenter.take_id_edited(" ")
    session.presenter.open_take()
    assert session.view.status == "Enter a take ID."
    session.gateway.open_take.assert_not_called()


def test_recording_a_repair_requires_an_open_take() -> None:
    session = Audition()
    choose_source = Mock()
    session.presenter.register_repair("", choose_source)
    choose_source.assert_not_called()
    assert not session.view.register_repair_enabled


def test_changing_the_take_id_blocks_repair_of_the_previous_take(
    audition: Audition,
) -> None:
    choose_source = Mock()
    audition.presenter.take_id_edited("take-2")
    audition.presenter.register_repair("", choose_source)
    choose_source.assert_not_called()
    assert not audition.view.register_repair_enabled


def test_invalid_join_times_are_reported_before_choosing_a_repaired_wav(
    audition: Audition,
) -> None:
    choose_source = Mock()
    audition.presenter.register_repair("800, no time", choose_source)
    choose_source.assert_not_called()
    assert "whole milliseconds" in audition.view.status


def test_cancelling_the_wav_selection_leaves_the_take_unchanged(
    audition: Audition,
) -> None:
    audition.presenter.register_repair("", lambda: "")
    audition.gateway.register_repair.assert_not_called()


def test_a_failed_repair_leaves_the_original_ready_for_retry(
    audition: Audition,
) -> None:
    audition.presenter.register_repair("", lambda: "render.wav")
    take_id, parent, source, cues, _, failed = (
        audition.gateway.register_repair.call_args.args
    )
    assert (take_id, parent, source, cues) == (
        "take-1",
        "take-1-original",
        "render.wav",
        (),
    )
    assert audition.view.status == "Recording repair…"
    assert not audition.view.register_repair_enabled

    failed("The repaired WAV could not be recorded.")
    assert audition.view.selected_audio_revision == "take-1-original"
    assert audition.view.register_repair_enabled
    assert audition.view.status == "The repaired WAV could not be recorded."


def test_the_producer_can_record_a_repair_with_the_listener_disabled(
    original_take: RegisteredTake,
) -> None:
    session = Audition(listener_available=False)
    session.open(original_take)
    assert session.view.register_repair_enabled
    assert not session.view.review_selected_enabled

    session.presenter.register_repair("800, 2200", lambda: "render.wav")
    _, _, _, cues, completed, _ = session.gateway.register_repair.call_args.args
    assert cues == (800, 2200)
    repair = AudioRevision("repair", "take-1-original", cues, 3000)
    repaired = replace(
        original_take,
        audio_revision="repair",
        audio_revisions=(*original_take.audio_revisions, repair),
    )
    audio = AuditionAudio("take-1", "repair", b"verified repair WAV")
    completed(OpenedTake(repaired, (), AudioLoad(audio)))
    assert session.view.status == "Repair recorded."
    assert session.view.selected_audio_revision == "repair"
    assert session.view.repair_joins == (800, 2200)
    assert tuple(row.label for row in session.view.audio_revisions) == (
        "Original",
        "Repair 1",
    )
    assert "Parent audio revision: take-1-original" in session.view.evidence
    with pytest.raises(FrozenInstanceError):
        session.view.audio_revisions[1].label = "Other repair"


def test_changing_the_take_id_blocks_switching_revisions_of_the_previous_take(
    audition: Audition,
) -> None:
    audition.presenter.take_id_edited("take-2")
    audition.presenter.select_audio_revision("take-1-edited-verse")
    audition.gateway.open_audio_revision.assert_not_called()


def test_selecting_the_open_revision_does_not_reload_it(audition: Audition) -> None:
    audition.presenter.select_audio_revision("take-1-original")
    audition.gateway.open_audio_revision.assert_not_called()


def test_revision_selection_requires_an_open_take() -> None:
    session = Audition()
    session.presenter.select_audio_revision("take-1-original")
    session.gateway.open_audio_revision.assert_not_called()


def test_playing_a_join_requires_an_open_take() -> None:
    session = Audition()
    session.presenter.play_repair_join()
    session.playback.play.assert_not_called()


def test_the_original_recording_has_no_repair_joins(audition: Audition) -> None:
    assert not audition.view.play_repair_join_enabled
    audition.presenter.play_repair_join()
    audition.playback.play.assert_not_called()


def test_a_whole_mix_repair_can_have_no_join_cues(
    audition: Audition, take_with_repairs: RegisteredTake
) -> None:
    audition.presenter.select_audio_revision("take-1-whole-mix")
    _, _, _, opened, _ = audition.gateway.open_audio_revision.call_args.args
    repair = replace(take_with_repairs, audio_revision="take-1-whole-mix")
    audio = AuditionAudio("take-1", "take-1-whole-mix", b"whole mix WAV")
    opened(OpenedTake(repair, (), AudioLoad(audio)))

    assert not audition.view.play_repair_join_enabled
    audition.presenter.play_repair_join()
    audition.playback.play.assert_not_called()


@pytest.fixture
def edited_verse(audition: Audition, take_with_repairs: RegisteredTake) -> Audition:
    audition.presenter.select_audio_revision("take-1-edited-verse")
    take_id, revision, _, opened, _ = (
        audition.gateway.open_audio_revision.call_args.args
    )
    assert (take_id, revision) == ("take-1", "take-1-edited-verse")
    repair = replace(take_with_repairs, audio_revision=revision)
    audio = AuditionAudio(take_id, revision, b"edited verse WAV")
    opened(OpenedTake(repair, (), AudioLoad(audio)))
    return audition


def test_playing_the_first_join_starts_no_earlier_than_the_repair(
    edited_verse: Audition,
) -> None:
    edited_verse.presenter.play_repair_join()
    edited_verse.playback.play.assert_called_once_with(
        b"edited verse WAV", AuditionWindow(0, 1800, "precise")
    )


def test_playing_the_last_join_stops_at_the_end_of_the_repair(
    edited_verse: Audition,
) -> None:
    edited_verse.presenter.select_repair_join(1)
    edited_verse.presenter.play_repair_join()
    assert edited_verse.view.status == "Playing repair join."
    edited_verse.playback.play.assert_called_once_with(
        b"edited verse WAV", AuditionWindow(1200, 3000, "precise")
    )


def test_clearing_the_join_selection_keeps_the_last_valid_cue(
    edited_verse: Audition,
) -> None:
    edited_verse.presenter.select_repair_join(1)
    edited_verse.presenter.select_repair_join(-1)
    assert edited_verse.view.repair_join_index == 1


def test_join_playback_waits_while_opening_another_revision(
    edited_verse: Audition,
) -> None:
    assert edited_verse.view.play_repair_join_enabled
    edited_verse.presenter.select_audio_revision("take-1-original")
    assert not edited_verse.view.play_repair_join_enabled


def test_blank_saved_review_id_prompts_for_an_identity() -> None:
    gateway = Mock(spec_set=TakeReviewGateway)
    gateway.listener_available.return_value = False
    presenter = _presenter(gateway, Mock())
    views: list[TakeReviewVm] = []
    presenter.vm.subscribe(views.append)
    presenter.saved_id_edited(" ")

    presenter.open_saved_review()

    assert views[-1].status == "Enter a saved review ID."
    gateway.open_saved_review.assert_not_called()


def test_window_can_read_the_next_snapshot_after_a_failed_review() -> None:
    gateway = Mock(spec_set=TakeReviewGateway)
    gateway.listener_available.return_value = False
    presenter = _presenter(gateway, Mock())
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
    presenter = _presenter(gateway, Mock())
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
    presenter = _presenter(gateway, playback)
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
    presenter = _presenter(gateway, Mock())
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
    presenter = _presenter(gateway, playback)
    presenter.saved_id_edited("review-1")
    presenter.open_saved_review()
    first = AuditionWindow(20, 50, "inferred")
    last = AuditionWindow(100, 200, "precise")
    findings = (
        Finding(("joy",), (0,), first, "Check joy."),
        Finding(("peace",), (1,), last, "Check peace."),
    )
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
    presenter = _presenter(gateway, playback)
    views: list[TakeReviewVm] = []
    presenter.vm.subscribe(views.append)
    presenter.saved_id_edited("review-1")
    presenter.open_saved_review()

    window = AuditionWindow(20, 50, "approximate")
    findings = (
        Finding(
            ("joy",), (0,), window, "Check the wording.", observed_words=("peace",)
        ),
        Finding(
            (),
            (),
            None,
            "Check the echo.",
            observed_words=("lift", "your", "voice"),
            voices=("backing",),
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
    assert "Check the wording." in views[-1].evidence
    assert "Check the echo." not in views[-1].evidence
    presenter.play_finding()
    playback.play.assert_called_once_with(b"verified WAV", window)

    presenter.select_finding(1)
    assert "Extra lyrics" in views[-1].evidence.splitlines()
    assert "Expected lyrics: None" in views[-1].evidence
    assert "Heard lyrics: lift your voice" in views[-1].evidence
    assert "Vocal part: backing" in views[-1].evidence
    assert "Check the echo." in views[-1].evidence
    assert "Check the wording." not in views[-1].evidence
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
    presenter = _presenter(gateway, Mock(spec_set=AudioPlayback))
    views: list[TakeReviewVm] = []
    presenter.vm.subscribe(views.append)
    presenter.saved_id_edited("review-1")
    presenter.open_saved_review()

    unresolved = Finding(
        ("joy", "joy"),
        (4, 5),
        None,
        "Check each repeat.",
        ("joy",),
        unresolved=True,
        voices=voices,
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
    presenter = _presenter(gateway, playback)
    views: list[TakeReviewVm] = []
    presenter.vm.subscribe(views.append)

    presenter.play_finding()
    presenter.saved_id_edited("review-1")
    presenter.open_saved_review()
    findings = (
        Finding(("joy",), (0,), AuditionWindow(20, 50, "inferred"), "Check joy."),
        Finding(("peace",), (1,), None, "Check peace."),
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
    presenter = _presenter(gateway, playback)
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
    presenter = _presenter(gateway, Mock(spec_set=AudioPlayback))
    views: list[TakeReviewVm] = []
    presenter.vm.subscribe(views.append)
    presenter.take_id_edited("take-1")
    presenter.open_take()
    placements = (
        ArrangementPlacement("Intro", "lead", ("sing",), PlacementOrigin.FIRST_USE),
        ArrangementPlacement(
            "Verse", "lead", ("hold", "fast"), PlacementOrigin.FIRST_USE
        ),
        ArrangementPlacement(
            "Verse",
            "backing",
            ("hold",),
            PlacementOrigin.ECHO,
            echo_of=1,
            overlaps_with=1,
        ),
        ArrangementPlacement(
            "Chorus", "lead", ("hold", "fast"), PlacementOrigin.REPEAT
        ),
        ArrangementPlacement(
            "Chorus", "backing", ("sing",), PlacementOrigin.ECHO, echo_of=0
        ),
        ArrangementPlacement(
            "Refrain", "choir", ("Oh", "joy!"), PlacementOrigin.REFRAIN
        ),
    )
    gateway.open_take.call_args.args[2](
        OpenedTake(
            RegisteredTake(
                "take-1", "audio-1", "arrangement", "1", placements, PASSAGE
            ),
            (),
            AudioLoad(None),
        )
    )

    assert views[-1].arrangement.splitlines() == [
        "Intro · lead: sing",
        "Verse · lead: hold fast",
        "Verse · backing (echo of placement 2) (overlaps lead): hold",
        "Chorus · lead (repeat): hold fast",
        "Chorus · backing (echo of placement 1): sing",
        "Refrain · choir (custom refrain): Oh joy!",
    ]


def test_screen_snapshots_are_immutable() -> None:
    gateway = Mock(spec_set=TakeReviewGateway)
    gateway.listener_available.return_value = True
    presenter = _presenter(gateway, Mock())
    views: list[TakeReviewVm] = []
    presenter.vm.subscribe(views.append)
    presenter.browse()
    gateway.browse_takes.call_args.args[0](
        (
            SongPassageTakes(
                SongPassageReference("plan-1", "1", "edition", 0, 8), ("take-1",)
            ),
        )
    )
    presenter.select_browsed_take("take-1")
    presenter.open_browsed_take()
    gateway.open_take.call_args.args[2](
        OpenedTake(
            RegisteredTake("take-1", "audio-1", "arrangement", "1", (), PASSAGE),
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
        Screening(
            "Words", "1", (CriterionAssessment("Music", "unassessed", "Needs audio."),)
        ),
    )


@pytest.mark.parametrize("sent", [None, "  Délicat.\n Soft.  "])
def test_open_take_distinguishes_approved_direction_from_generated_input(
    original_take: RegisteredTake, sent: str | None
) -> None:
    from bible_music.desktop_adapter.take_review_gateway_contract import Generation

    prompt = "  Délicat.\n Soft.  "
    request = Generation(
        "run-1", "operation-2", "Studio", "Sing\nagain.", "Solo", prompt, sent
    )
    session = Audition()
    session.open(replace(original_take, generation=request))
    shown = session.view.arrangement
    assert f"Approved prompt\n{prompt}\n" in shown
    assert ("Prompt not sent" if sent is None else "Prompt sent verbatim") in shown
    assert "Studio · Solo" in shown
    assert "Lyrics sent\nSing\nagain." in shown
    assert "Run · run-1" in shown
    assert "Operation · operation-2" in shown


def test_a_late_recording_refreshes_the_catalog_without_stopping_playback_or_changing_selection() -> (
    None
):
    gateway = Mock(spec_set=TakeReviewGateway)
    playback = Mock()
    presenter = _presenter(gateway, playback)
    views: list[TakeReviewVm] = []
    presenter.vm.subscribe(views.append)
    presenter.browse()
    gateway.browse_takes.call_args.args[0]((SongPassageTakes(PASSAGE, ("older",)),))
    presenter.select_browsed_take("older")
    playback.stop.reset_mock()

    presenter.refresh_catalog()
    gateway.browse_takes.call_args.args[0](
        (SongPassageTakes(PASSAGE, ("older", "new")),)
    )

    assert views[-1].catalog[0].take_ids == ("older", "new")
    assert views[-1].browsed_take_id == "older" and views[-1].idle
    playback.stop.assert_not_called()


def test_arrivals_during_a_catalog_read_coalesce_into_a_fresh_read() -> None:
    gateway = Mock(spec_set=TakeReviewGateway)
    presenter = _presenter(gateway, Mock())
    views: list[TakeReviewVm] = []
    presenter.vm.subscribe(views.append)
    presenter.browse()
    presenter.refresh_catalog()
    presenter.refresh_catalog()
    assert gateway.browse_takes.call_count == 1
    gateway.browse_takes.call_args.args[0](())
    assert gateway.browse_takes.call_count == 2 and not views[-1].idle
    gateway.browse_takes.call_args.args[0]((SongPassageTakes(PASSAGE, ("one", "two")),))
    assert gateway.browse_takes.call_count == 2 and views[-1].idle
    assert views[-1].catalog[0].take_ids == ("one", "two")
    assert views[-1].status == "Takes listed."


@pytest.mark.parametrize("during_open", [False, True])
def test_late_blind_review_updates_only_its_open_original_without_interrupting_playback(
    original_take: RegisteredTake, during_open: bool
) -> None:
    session = Audition()
    session.presenter.take_id_edited(original_take.take_id)
    session.presenter.open_take()
    _, _, opened, _ = session.gateway.open_take.call_args.args
    take = OpenedTake(original_take, (), AudioLoad(None))
    if not during_open:
        opened(take)
    session.playback.stop.reset_mock()
    ref = original_take.performance.audio
    saved = ReviewSummary(
        "auto", "Local", "full_mix", "match", "2026-11-20T12:00:00+00:00"
    )
    session.presenter.review_saved(ref, saved)
    if during_open:
        opened(take)
    session.presenter.select_history_review("auto")
    session.presenter.review_saved(ref, saved)
    session.presenter.review_saved(
        replace(ref, revision="repair"), replace(saved, review_id="other")
    )
    session.presenter.review_saved(
        replace(ref, take_id="another"), replace(saved, review_id="another")
    )
    assert [item.review_id for item in session.view.history] == ["auto"]
    assert session.view.history_review_id == "auto"
    session.playback.stop.assert_not_called()
