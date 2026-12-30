from copy import replace
from unittest.mock import Mock

import pytest

from bible_music.desktop_adapter.arrangement_presenter import (
    Arrangement,
    ArrangementGateway,
    ArrangementPresenter,
    ArrangementVm,
    Brief,
    Direction,
    Placement,
)
from bible_music.desktop_adapter.generation_presenter import (
    Allowance,
    GenerationConsent,
    GenerationInspection,
    GenerationVm,
    HistoryEntry,
    Offer,
)
from bible_music.desktop_adapter.objective_presenter import (
    Batch,
    BatchOffer,
    DelegationConsent,
    Generator,
    ObjectiveInspection,
)
from tests.fixtures.arrangement_presentations import (
    DELEGATED_BRIEF,
    JAZZ_CHORUS,
    SHARED_REFRAIN,
)
from tests.fixtures.generation_presentations import PREVIEW, completed_generation

pytestmark = [pytest.mark.unit, pytest.mark.q2]

SONG = "Song passage 2"


class Editor:
    def __init__(self) -> None:
        self.gateway = Mock(spec_set=ArrangementGateway)
        self.offer = Offer("free", 1, 0, None)
        self.operations: tuple[HistoryEntry, ...] = ()
        self.gateway.inspect_generation.side_effect = (
            lambda song, approval, loaded, failed: loaded(
                GenerationInspection(self.offer, self.operations)
            )
        )
        self.presenter = ArrangementPresenter[str](self.gateway)
        self.views: list[ArrangementVm] = []
        self.presenter.vm.subscribe(self.views.append)

    @property
    def view(self) -> ArrangementVm:
        return self.views[-1]

    @property
    def generation(self) -> GenerationVm:
        return self.view.generation

    def open(self, approval: Arrangement | None = None) -> None:
        self.presenter.open_song(SONG)
        _, loaded, _ = self.gateway.latest.call_args.args
        loaded(approval)


@pytest.fixture
def editor() -> Editor:
    return Editor()


@pytest.fixture
def previewed_chorus(editor: Editor) -> Editor:
    editor.open(JAZZ_CHORUS)
    editor.presenter.preview()
    _, _, proposed, _ = editor.gateway.preview.call_args.args
    proposed(replace(JAZZ_CHORUS, arrangement_id="new-chorus"))
    assert editor.view.approve_enabled
    return editor


def test_opening_a_song_waits_for_its_latest_approval_before_preview(
    editor: Editor,
) -> None:
    assert not editor.view.closed
    assert not editor.view.preview_enabled
    editor.presenter.open_song(SONG)
    song, loaded, _ = editor.gateway.latest.call_args.args
    assert song == SONG
    assert not editor.view.preview_enabled
    assert not editor.view.approve_enabled

    loaded(None)
    assert not editor.view.closed
    assert editor.view.preview_enabled
    assert not editor.view.approve_enabled
    assert editor.view.description == ""


def test_reopened_approval_distinguishes_original_guidance_from_the_treatment(
    editor: Editor,
) -> None:
    editor.open(JAZZ_CHORUS)
    restored = editor.view.directions
    assert restored.genre_authority == "Guided"
    assert restored.genre == "Try EDM"
    assert restored.prompt == "  Genre: Jazz\nQuiet.  "
    assert restored.latitude == "Wide"
    assert restored.fixed_structure == "Single terminal chorus"
    assert editor.view.description == (
        "Approved arrangement · fifth · revision 3\n"
        "Structure · Single terminal chorus\nGenre · Jazz\n"
        "Prompt ·   Genre: Jazz\nQuiet.  \n\n"
        "1. Verse · Lead · Scripture · words 5–6\nWe sing\n\n"
        "2. Chorus · All · Scripture · words 7–8\nwith joy."
    )
    assert not editor.view.approve_enabled


def test_the_first_preview_delegates_all_three_choices(editor: Editor) -> None:
    editor.open()
    editor.presenter.preview()
    song, brief, _, _ = editor.gateway.preview.call_args.args
    assert song == SONG
    assert brief == DELEGATED_BRIEF
    assert not editor.view.preview_enabled
    assert not editor.view.approve_enabled


def test_proposal_numbers_the_source_words_repeats_and_simultaneous_voices(
    editor: Editor,
) -> None:
    editor.open()
    editor.presenter.preview()
    _, _, proposed, _ = editor.gateway.preview.call_args.args
    proposed(
        replace(
            JAZZ_CHORUS,
            structure="Repeated Scripture chorus",
            brief=DELEGATED_BRIEF,
            placements=(
                Placement("Verse", "Lead", "We sing", "Scripture", 4, 6),
                Placement("Response", "Choir", "sing", "Echo of 1", 5, 6, 0),
                Placement("Chorus", "All", "with joy.", "Scripture", 6, 8),
                Placement("Echo", "Choir", "joy.", "Echo of 3", 7, 8, 2),
                Placement("Chorus", "All", "with joy.", "Repeat", 6, 8),
            ),
        )
    )
    lines = editor.view.description.splitlines()
    assert lines[0] == "Proposed arrangement · fifth · revision 3"
    assert "2. Response · Choir · Echo of 1 · word 6 · overlaps 1" in lines
    assert "4. Echo · Choir · Echo of 3 · word 8 · overlaps 3" in lines
    assert "5. Chorus · All · Repeat · words 7–8" in lines
    assert editor.view.approve_enabled


def test_a_failed_save_leaves_the_brief_ready_for_a_fresh_preview(
    previewed_chorus: Editor,
) -> None:
    editor = previewed_chorus
    editor.presenter.approve()
    song, arrangement_id, _, failed = editor.gateway.approve.call_args.args
    assert (song, arrangement_id) == (SONG, "new-chorus")
    assert not editor.view.approve_enabled
    assert not editor.view.preview_enabled
    failed("Could not save.")
    assert editor.view.description == "Could not save."
    assert editor.view.preview_enabled
    assert not editor.view.approve_enabled
    editor.presenter.approve()
    editor.gateway.approve.assert_called_once()

    fresh = replace(JAZZ_CHORUS, arrangement_id="sixth")
    editor.presenter.preview()
    _, brief, proposed, _ = editor.gateway.preview.call_args.args
    assert brief == JAZZ_CHORUS.brief
    proposed(fresh)
    editor.presenter.approve()
    _, arrangement_id, saved, _ = editor.gateway.approve.call_args.args
    assert arrangement_id == "sixth"
    saved(fresh)
    assert editor.view.description.startswith(
        "Approved arrangement · sixth · revision 3"
    )
    assert not editor.view.approve_enabled
    assert editor.view.preview_enabled


def test_editing_the_brief_discards_the_displayed_proposal(
    previewed_chorus: Editor,
) -> None:
    editor = previewed_chorus
    editor.presenter.edit(replace(editor.view.directions, latitude="Narrow"))
    assert not editor.view.approve_enabled
    assert editor.view.description == ""
    editor.presenter.approve()
    editor.gateway.approve.assert_not_called()


@pytest.mark.parametrize(
    ("approval", "expected", "enabled"),
    [
        pytest.param(
            JAZZ_CHORUS,
            Direction("Fixed", "Single terminal chorus"),
            True,
            id="fixed-chorus",
        ),
        pytest.param(
            SHARED_REFRAIN,
            Direction("Guided", "Use the shared refrain"),
            True,
            id="guided-refrain",
        ),
        pytest.param(JAZZ_CHORUS, Direction("Delegated"), False, id="previously-fixed"),
        pytest.param(
            SHARED_REFRAIN,
            Direction("Delegated"),
            False,
            id="previously-guided",
        ),
    ],
)
def test_only_the_active_structure_direction_reaches_the_artist(
    editor: Editor,
    approval: Arrangement,
    expected: Direction,
    enabled: bool,
) -> None:
    editor.open(approval)
    editor.presenter.edit(
        replace(editor.view.directions, structure_authority=expected.authority)
    )
    assert editor.view.structure_enabled is enabled
    editor.presenter.preview()
    _, brief, _, _ = editor.gateway.preview.call_args.args
    assert brief.structure == expected


def test_delegating_genre_and_prompt_omits_the_old_text_but_keeps_the_refrain(
    editor: Editor,
) -> None:
    editor.open(SHARED_REFRAIN)
    editor.presenter.edit(
        replace(
            editor.view.directions,
            genre_authority="Delegated",
            prompt_authority="Delegated",
        )
    )
    assert not editor.view.genre_enabled
    assert not editor.view.prompt_enabled
    editor.presenter.preview()
    _, brief, _, _ = editor.gateway.preview.call_args.args
    assert brief == Brief(
        Direction("Guided", "Use the shared refrain"),
        Direction("Delegated"),
        Direction("Delegated"),
        "Wide",
        "Remember, remember!",
    )


def test_authorized_refrain_words_have_no_scripture_range(editor: Editor) -> None:
    editor.open(SHARED_REFRAIN)
    assert editor.view.description.endswith(
        "2. Refrain · All · Custom refrain\nRemember, remember!"
    )


def test_failed_lookup_discards_the_old_proposal_and_starts_the_new_song_with_a_clean_brief(
    previewed_chorus: Editor,
) -> None:
    editor = previewed_chorus
    editor.presenter.open_song("Song passage 3")
    _, _, failed = editor.gateway.latest.call_args.args
    assert not editor.view.approve_enabled
    assert not editor.view.preview_enabled
    failed("Unavailable.")
    assert editor.view.description == "Unavailable."
    assert not editor.view.approve_enabled
    assert editor.view.preview_enabled
    editor.presenter.preview()
    song, brief, _, _ = editor.gateway.preview.call_args.args
    assert (song, brief) == ("Song passage 3", DELEGATED_BRIEF)


def test_failed_replacement_discards_the_old_proposal_but_keeps_the_brief(
    previewed_chorus: Editor,
) -> None:
    editor = previewed_chorus
    editor.presenter.preview()
    _, _, _, failed = editor.gateway.preview.call_args.args
    assert not editor.view.approve_enabled
    assert not editor.view.preview_enabled
    failed("Unavailable.")
    assert editor.view.description == "Unavailable."
    assert not editor.view.approve_enabled
    assert editor.view.preview_enabled
    editor.presenter.preview()
    song, brief, _, _ = editor.gateway.preview.call_args.args
    assert (song, brief) == (SONG, JAZZ_CHORUS.brief)


def test_busy_editor_ignores_other_actions_until_the_operation_finishes(
    editor: Editor,
) -> None:
    editor.presenter.approve()
    editor.presenter.preview()
    editor.gateway.preview.assert_not_called()
    assert editor.presenter.open_song(SONG)
    assert not editor.presenter.open_song("Song passage 3")
    editor.presenter.edit(replace(editor.view.directions, refrain="Remember!"))
    editor.presenter.preview()
    editor.presenter.approve()
    editor.gateway.latest.assert_called_once()
    editor.gateway.preview.assert_not_called()
    editor.gateway.approve.assert_not_called()
    _, loaded, _ = editor.gateway.latest.call_args.args
    loaded(None)
    assert editor.view.directions.refrain == ""


def test_a_late_subscriber_sees_the_current_read_only_snapshot(editor: Editor) -> None:
    editor.open(JAZZ_CHORUS)
    later: list[ArrangementVm] = []
    editor.presenter.vm.subscribe(later.append)
    assert later == [editor.view]
    assert later[0].genre_enabled and later[0].prompt_enabled
    with pytest.raises(AttributeError):
        later[0].directions.prompt = "Updated"
    with pytest.raises(AttributeError):
        later[0].approve_enabled = True


def test_an_echo_far_into_the_edition_keeps_its_exact_word_number(
    editor: Editor,
) -> None:
    editor.open(
        replace(
            JAZZ_CHORUS,
            placements=(
                Placement("Verse", "Lead", "We", "Scripture", 303, 304),
                Placement("Chorus", "Lead", "call", "Scripture", 304, 305),
                Placement("Chorus", "Choir", "call", "Echo of 2", 304, 305, 1),
            ),
        )
    )
    assert (
        "3. Chorus · Choir · Echo of 2 · word 305 · overlaps 2"
        in editor.view.description.splitlines()
    )


def test_requesting_close_during_a_save_waits_for_its_result(
    previewed_chorus: Editor,
) -> None:
    editor = previewed_chorus
    editor.presenter.approve()
    assert not editor.presenter.request_close()
    assert editor.view.busy
    assert not editor.view.closed
    _, proposal_id, saved, _ = editor.gateway.approve.call_args.args
    saved(replace(JAZZ_CHORUS, arrangement_id=proposal_id))
    assert editor.view.closed
    assert editor.presenter.request_close()


def test_generation_uses_the_displayed_approval_and_refreshes_the_allowance(
    editor: Editor,
) -> None:
    editor.open(JAZZ_CHORUS)
    editor.presenter.set_attempts(5)
    assert "5 attempts remaining" in editor.generation.offer
    assert editor.generation.limits_editable
    editor.presenter.generate()
    assert editor.view.busy and not editor.generation.generate_enabled
    assert "Generating" in editor.generation.status
    editor.presenter.generate()
    editor.gateway.generate.assert_called_once()
    song, approval, limit, saved, _ = editor.gateway.generate.call_args.args
    assert (song, approval, limit) == (SONG, JAZZ_CHORUS, GenerationConsent(5, 0, None))
    editor.offer = Offer("free", 1, 0, Allowance(5, 4, 0, 0, 0, 0))
    saved(completed_generation(("spoken",)))
    assert editor.generation.status == "Saved take spoken"
    assert editor.generation.generate_enabled and not editor.generation.limits_editable
    assert "4 attempts remaining" in editor.generation.offer
    editor.presenter.edit(editor.view.directions)
    assert not editor.generation.offer
    assert not editor.generation.generate_label
    assert not editor.generation.generate_enabled
    editor.presenter.generate()
    editor.gateway.generate.assert_called_once()


def test_exhaustion_explains_why_another_take_is_unavailable(editor: Editor) -> None:
    editor.offer = Offer(
        "free",
        1,
        0,
        Allowance(2, 0, 5_000_000_000, 1_250_000_000, 2_000_000_000, 1_750_000_000),
        refusal="Insufficient attempts.",
    )
    editor.open(JAZZ_CHORUS)
    editor.presenter.set_attempts(9)
    assert editor.generation.attempts == 2
    assert (
        editor.generation.offer
        == "Insufficient attempts. · 1 spoken performance · $0.00 maximum · 0 attempts remaining\n"
        "Run · $5.00 cap · $1.25 settled · $0.00 calculated · $2.00 reserved · $1.75 available"
    )
    assert not editor.generation.generate_enabled
    editor.presenter.generate()
    editor.gateway.generate.assert_not_called()


def test_failed_allowance_refresh_keeps_the_result_and_blocks_another_request(
    editor: Editor,
) -> None:
    editor.offer = Offer(
        "quoted", 1, 45_000_000, None, preview=PREVIEW, confirmation="first"
    )
    editor.open(JAZZ_CHORUS)
    editor.presenter.set_cap_cents(5)
    editor.presenter.inspect_request(True)
    editor.presenter.generate()
    editor.presenter.set_attempts(8)
    assert editor.generation.attempts == 3
    editor.gateway.inspect_generation.side_effect = (
        lambda song, approval, loaded, failed: failed("Run unavailable.")
    )
    editor.gateway.generate.call_args.args[3](completed_generation(("song",)))
    assert editor.generation.status == "Saved take song Run unavailable."
    assert not editor.generation.offer
    assert not editor.generation.inspecting
    assert not editor.generation.request_preview
    assert not editor.generation.generate_label
    assert not editor.generation.generate_enabled
    assert editor.view.preview_enabled


@pytest.mark.parametrize(
    ("takes", "status"),
    [
        (("first", "second"), "Saved takes first, second"),
        (("first",), "Saved take first · 1 of 2 recordings available"),
        ((), "No usable recordings · 2 attempts used"),
    ],
)
def test_one_request_uses_both_attempts_even_when_recordings_are_missing(
    editor: Editor, takes: tuple[str, ...], status: str
) -> None:
    editor.offer = Offer("free", 2, 0, None)
    editor.open(JAZZ_CHORUS)
    assert "2 spoken performances" in editor.generation.offer
    editor.presenter.set_attempts(1)
    assert not editor.generation.generate_enabled
    editor.presenter.set_attempts(2)
    assert editor.generation.generate_enabled
    editor.presenter.generate()
    editor.offer = Offer(
        "free", 2, 0, Allowance(2, 0, 0, 0, 0, 0), refusal="Insufficient attempts."
    )
    editor.gateway.generate.call_args.args[3](completed_generation(takes, 2))
    assert editor.generation.status == status
    assert not editor.generation.generate_enabled


def test_no_usable_audio_after_one_accepted_attempt(editor: Editor) -> None:
    editor.open(JAZZ_CHORUS)
    editor.presenter.generate()
    editor.gateway.generate.call_args.args[3](completed_generation(()))
    assert editor.generation.status == "No usable recordings · 1 attempt used"


def test_a_producer_can_resume_the_selected_earlier_operation_even_at_the_attempt_limit(
    editor: Editor,
) -> None:
    partial = replace(completed_generation(("one",), 2), pending=1, outstanding=True)
    editor.offer = Offer(
        "free", 1, 0, Allowance(2, 0, 0, 0, 0, 0), refusal="Insufficient attempts."
    )
    editor.operations = (HistoryEntry(partial, can_resume=True),)
    editor.open(JAZZ_CHORUS)
    assert not editor.generation.generate_enabled
    progress = editor.generation.progress
    assert "1 recording to retrieve" in progress
    assert "$1.75 settled" in progress
    assert "$3.00 maximum" in progress
    assert "original" in progress and "revision 3" in progress
    assert editor.generation.can_resume
    editor.presenter.resume()
    editor.presenter.resume()
    assert editor.view.busy
    editor.gateway.resume.assert_called_once()
    run, operation_id, saved, _ = editor.gateway.resume.call_args.args
    assert (run, operation_id) == ("run", "operation")
    result = completed_generation(("one", "two"), 2)
    editor.operations = (HistoryEntry(result, can_resume=False),)
    saved(result)
    assert not editor.view.busy
    assert editor.generation.status == "Saved takes one, two"
    editor.presenter.resume()
    editor.gateway.resume.assert_called_once()
    editor.gateway.generate.assert_not_called()


def test_invalid_selection_cannot_resume_another_operation(editor: Editor) -> None:
    editor.presenter.resume()
    pending = replace(completed_generation(()), pending=1, outstanding=True)
    editor.offer = Offer(
        "free", 1, 0, Allowance(1, 0, 0, 0, 0, 0), refusal="Insufficient attempts."
    )
    editor.operations = (HistoryEntry(pending, can_resume=True),)
    editor.open(JAZZ_CHORUS)
    for index in (-1, 1, 2):
        editor.presenter.select_operation(index)
        editor.presenter.resume()
    editor.gateway.resume.assert_not_called()


def test_resume_targets_the_selected_request_when_several_are_outstanding(
    editor: Editor,
) -> None:
    first = replace(completed_generation(()), pending=1, outstanding=True)
    second = replace(first, operation_id="next")
    editor.offer = Offer(
        "free", 1, 0, Allowance(2, 0, 0, 0, 0, 0), refusal="Insufficient attempts."
    )
    editor.operations = (
        HistoryEntry(first, can_resume=True),
        HistoryEntry(second, can_resume=True),
    )
    editor.open(JAZZ_CHORUS)
    assert editor.generation.selected == 1
    editor.presenter.select_operation(0)
    editor.presenter.resume()
    editor.presenter.select_operation(1)
    assert editor.generation.selected == 0
    editor.gateway.resume.assert_called_once()
    assert editor.gateway.resume.call_args.args[:2] == ("run", "operation")


def test_unavailable_generator_keeps_the_remaining_attempts_visible(
    editor: Editor,
) -> None:
    editor.offer = Offer(
        "unavailable",
        0,
        None,
        Allowance(3, 1, 0, 0, 0, 0),
        refusal="Choose another generator.",
    )
    editor.open(JAZZ_CHORUS)
    assert "Choose another generator. · 1 attempt remaining" in editor.generation.offer
    assert not editor.generation.generate_enabled
    editor.presenter.generate()
    editor.gateway.generate.assert_not_called()


def test_a_pair_requires_inspection_and_the_full_budget_before_authorization(
    editor: Editor,
) -> None:
    editor.offer = Offer(
        "quoted", 2, 90_000_000, None, preview=PREVIEW, confirmation="inspected"
    )
    editor.open(JAZZ_CHORUS)
    assert not editor.generation.inspecting
    assert not editor.generation.generate_enabled
    assert not editor.generation.speech_available
    editor.presenter.set_cap_cents(9)
    assert (
        "Run · $0.09 cap · $0.00 settled · $0.00 calculated · $0.00 reserved · $0.09 available"
        in editor.generation.offer
    )
    assert not editor.generation.generate_enabled
    editor.presenter.inspect_request(True)
    assert editor.generation.generate_enabled
    assert editor.generation.generate_label == "Authorize 2 performances · up to $0.09"
    editor.presenter.set_attempts(1)
    assert "Insufficient attempts" in editor.generation.offer
    assert not editor.generation.generate_enabled
    editor.presenter.set_attempts(2)
    editor.presenter.set_cap_cents(8)
    assert "Insufficient run budget" in editor.generation.offer
    assert not editor.generation.generate_enabled
    editor.presenter.generate()
    editor.gateway.generate.assert_not_called()
    editor.presenter.set_cap_cents(14)
    editor.presenter.generate()
    _, _, consent, _, failed = editor.gateway.generate.call_args.args
    assert consent.attempts_per_song == 2
    assert consent.budget_billionths == 140_000_000
    assert consent.confirmation == "inspected"
    editor.offer = replace(
        editor.offer, confirmation="new", price_billionths=95_000_000
    )
    failed("Price changed.")
    assert not editor.generation.generate_enabled
    assert editor.generation.status == "Price changed."
    assert "$0.095 maximum" in editor.generation.offer
    editor.presenter.inspect_request(True)
    assert editor.generation.generate_enabled


def test_editing_the_prompt_withdraws_the_inspected_request(editor: Editor) -> None:
    editor.offer = Offer(
        "quoted", 2, 90_000_000, None, preview=PREVIEW, confirmation="inspected"
    )
    editor.open(JAZZ_CHORUS)
    editor.presenter.set_cap_cents(9)
    editor.presenter.inspect_request(True)
    assert editor.generation.generate_enabled

    editor.presenter.edit(replace(editor.view.directions, prompt="Acoustic guitar"))
    assert not editor.generation.inspecting
    assert not editor.generation.request_preview
    assert not editor.generation.generate_enabled
    editor.presenter.generate()
    editor.gateway.generate.assert_not_called()


def test_a_saved_run_keeps_its_exact_cap_and_outstanding_holds(editor: Editor) -> None:
    saved = Allowance(6, 2, 195_000_000, 45_000_000, 60_000_000, 90_000_000)
    editor.offer = Offer(
        "quoted", 2, 90_000_000, saved, preview=PREVIEW, confirmation="last"
    )
    editor.open(JAZZ_CHORUS)
    editor.presenter.set_cap_cents(200)
    editor.presenter.set_attempts(7)
    assert not editor.generation.limits_editable and editor.generation.attempts == 6
    assert (
        "$0.195 cap · $0.045 settled · $0.00 calculated · $0.06 reserved · $0.09 available"
        in editor.generation.offer
    )
    assert not editor.generation.generate_enabled
    editor.presenter.inspect_request(True)
    assert editor.generation.generate_enabled
    editor.presenter.generate()
    assert editor.gateway.generate.call_args.args[2] == GenerationConsent(
        6, 195_000_000, "last"
    )
    editor.presenter.set_cap_cents(300)
    editor.presenter.inspect_request(False)
    assert editor.generation.inspecting and "$0.195 cap" in editor.generation.offer


def test_inspection_alone_never_enables_submission(editor: Editor) -> None:
    editor.offer = Offer(
        "inspection only", 1, None, None, refusal="Preview only", preview=PREVIEW
    )
    editor.open(JAZZ_CHORUS)
    editor.presenter.inspect_request(True)
    assert "Maximum unknown" in editor.generation.offer
    assert not editor.generation.generate_enabled
    editor.presenter.generate()
    editor.gateway.generate.assert_not_called()


def test_an_outstanding_request_without_a_recovery_route_stays_visible(
    editor: Editor,
) -> None:
    editor.operations = (
        HistoryEntry(
            replace(completed_generation(()), pending=1, outstanding=True),
            can_resume=False,
        ),
    )
    editor.open(JAZZ_CHORUS)
    assert "Restore the original generator" in editor.generation.progress
    editor.presenter.resume()
    editor.gateway.resume.assert_not_called()


def test_recovery_keeps_the_current_approval_and_inspected_request(
    editor: Editor,
) -> None:
    done = completed_generation(("first",))
    pending = replace(done, take_ids=(), outstanding=True, pending=1)
    editor.operations = (HistoryEntry(pending, True),)
    editor.offer = Offer("quoted", 1, 30, None, preview=PREVIEW, confirmation="terms")
    editor.open(JAZZ_CHORUS)
    editor.presenter.inspect_request(True)
    before = editor.view

    editor.operations = (HistoryEntry(done, False),)
    editor.presenter.recovered(done)

    assert editor.view.description == before.description
    assert editor.view.directions == before.directions
    assert editor.generation.inspecting
    assert not editor.generation.can_resume
    assert editor.generation.status == "Saved take first"


def test_recovery_blocks_actions_on_the_old_request_until_inspection_finishes(
    editor: Editor,
) -> None:
    done = completed_generation(("first",))
    accepted = replace(
        done,
        status="ACCEPTED",
        charge_billionths=None,
        calculated_billionths=3_000_000_000,
        awaiting_results=True,
        take_ids=(),
        outstanding=True,
    )
    editor.operations = (HistoryEntry(accepted, can_resume=True),)
    editor.open(JAZZ_CHORUS)
    assert editor.generation.generate_enabled and editor.generation.can_resume
    editor.gateway.inspect_generation.side_effect = None

    editor.presenter.recovered(done)
    assert editor.view.busy and not editor.generation.generate_enabled
    editor.presenter.resume()
    editor.presenter.generate()
    editor.gateway.resume.assert_not_called()
    editor.gateway.generate.assert_not_called()

    inspected = editor.gateway.inspect_generation.call_args.args[2]
    inspected(GenerationInspection(editor.offer, (HistoryEntry(done, False),)))
    assert not editor.view.busy and editor.generation.generate_enabled
    assert not editor.generation.can_resume
    assert "$1.75 settled" in editor.generation.progress


def test_a_commit_during_inspection_refreshes_before_exposing_the_stale_result(
    editor: Editor,
) -> None:
    old = completed_generation(("older",))
    done = completed_generation(("new",))
    pending = replace(done, take_ids=(), outstanding=True, pending=1)
    editor.gateway.inspect_generation.side_effect = None
    editor.open(JAZZ_CHORUS)
    first = editor.gateway.inspect_generation.call_args.args[2]
    editor.presenter.recovered(old)
    editor.presenter.recovered(done)
    first(GenerationInspection(editor.offer, (HistoryEntry(pending, True),)))
    assert editor.view.busy
    second = editor.gateway.inspect_generation.call_args.args[2]
    second(GenerationInspection(editor.offer, (HistoryEntry(done, False),)))
    assert not editor.view.busy
    assert editor.generation.status == "Saved take new"
    assert not editor.generation.can_resume


def test_only_changed_evidence_for_a_displayed_request_triggers_inspection(
    editor: Editor,
) -> None:
    done = completed_generation(("saved",))
    pending = replace(done, take_ids=(), outstanding=True, pending=1)
    editor.operations = (HistoryEntry(pending, True),)
    editor.open(JAZZ_CHORUS)
    editor.gateway.inspect_generation.reset_mock()
    before = editor.view
    editor.presenter.recovered(replace(done, run_id="other"))
    editor.presenter.recovered(replace(done, operation_id="other"))
    editor.presenter.recovered(replace(pending))
    assert editor.view == before
    editor.gateway.inspect_generation.assert_not_called()


def test_a_late_save_leaves_the_draft_intact_and_announces_the_new_recording(
    editor: Editor,
) -> None:
    heard: list[tuple[str, ...]] = []
    editor.presenter.recorded.subscribe(heard.append)
    editor.open(JAZZ_CHORUS)
    editor.presenter.edit(replace(editor.view.directions, prompt="A work in progress"))
    draft = editor.view
    editor.presenter.recovered(completed_generation(("new",)))
    assert heard == [("new",)]
    assert editor.view == draft


def test_close_while_refreshing_never_starts_another_inspection(editor: Editor) -> None:
    editor.gateway.inspect_generation.side_effect = None
    editor.open(JAZZ_CHORUS)
    editor.presenter.recovered(completed_generation(("one",)))
    assert not editor.presenter.request_close()
    editor.presenter.recovered(completed_generation(("two",)))
    editor.gateway.inspect_generation.call_args.args[2](
        GenerationInspection(editor.offer, ())
    )
    assert editor.view.closed
    assert editor.gateway.inspect_generation.call_count == 1


def test_local_review_consent_applies_to_one_generation_only(editor: Editor) -> None:
    editor.open(JAZZ_CHORUS)
    assert not editor.generation.automatic_review
    editor.presenter.set_automatic_review(True)
    assert editor.generation.automatic_review
    editor.presenter.generate()
    _, _, consent, saved, _ = editor.gateway.generate.call_args.args
    assert consent.automatic_review
    saved(completed_generation(("first",)))
    assert not editor.generation.automatic_review
    editor.presenter.generate()
    assert not editor.gateway.generate.call_args.args[2].automatic_review


def test_only_an_approval_can_open_an_objective_and_inspection_never_saves(
    editor: Editor,
) -> None:
    editor.open()
    assert not editor.view.objective_available
    editor.presenter.open_objective()
    editor.open(JAZZ_CHORUS)
    assert editor.view.objective_available
    editor.gateway.inspect_objective.assert_not_called()
    editor.presenter.open_objective()
    assert editor.view.busy
    song, loaded, _ = editor.gateway.inspect_objective.call_args.args
    assert song == SONG
    loaded(ObjectiveInspection(Generator("apple", "speech", None), None))
    assert not editor.view.busy
    objective = editor.view.objective
    assert objective.generator == "apple · speech"
    assert objective.count == 1 and not objective.automatic_review
    assert objective.can_save and not objective.saved
    editor.gateway.save_objective.assert_not_called()


def test_save_freezes_the_approved_choices_without_toggling_manual_review(
    editor: Editor,
) -> None:
    editor.open(JAZZ_CHORUS)
    editor.presenter.open_objective()
    studio = Generator("studio", "song", "o2")
    editor.gateway.inspect_objective.call_args.args[1](
        ObjectiveInspection(studio, None)
    )
    editor.presenter.edit_objective(5, True)
    editor.presenter.save_objective()
    assert editor.view.busy
    editor.presenter.save_objective()
    editor.gateway.save_objective.assert_called_once()
    song, draft, saved, _ = editor.gateway.save_objective.call_args.args
    assert song == SONG
    assert draft == Batch("fifth", "3", studio, 5, True)
    saved(ObjectiveInspection(studio, draft))
    assert not editor.view.busy
    assert not editor.generation.automatic_review
    assert editor.view.objective.saved == (
        "5 performances · studio · song · o2 · Automatic blind review\n"
        "Arrangement fifth · revision 3 · No work authorized"
    )
    assert not editor.view.objective.can_save
    editor.gateway.generate.assert_not_called()


def test_leaving_the_objective_returns_to_the_manual_offer_without_commissioning(
    editor: Editor,
) -> None:
    editor.open(JAZZ_CHORUS)
    editor.presenter.open_objective()
    generator = Generator("local", "speech", None)
    earlier = Batch("earlier", "1", generator, 1, False)
    editor.gateway.inspect_objective.call_args.args[1](
        ObjectiveInspection(generator, earlier)
    )
    objective = editor.view.objective
    assert (
        objective.saved
        == "1 performance · local · speech · Manual review\nArrangement earlier · revision 1 · No work authorized"
    )
    assert objective.arrangement == "Arrangement fifth · revision 3"
    assert objective.can_save
    editor.presenter.inspect_request(False)
    assert editor.view.objective is None
    assert editor.generation.generate_enabled
    editor.presenter.save_objective()
    editor.gateway.save_objective.assert_not_called()


def test_failed_inspection_cannot_save_old_choices(editor: Editor) -> None:
    editor.open(JAZZ_CHORUS)
    editor.presenter.open_objective()
    editor.presenter.open_objective()
    editor.presenter.edit_objective(3, True)
    editor.presenter.save_objective()
    editor.gateway.inspect_objective.assert_called_once()
    editor.gateway.inspect_objective.call_args.args[2]("Workspace unavailable")
    view = editor.view.objective
    assert not editor.view.busy and view.error == "Workspace unavailable"
    assert not view.can_save and not view.generator and not view.saved
    assert view.count == 1 and not view.automatic_review
    editor.presenter.edit_objective(5, True)
    editor.presenter.save_objective()
    editor.gateway.save_objective.assert_not_called()


def test_reopening_saves_only_a_distinct_intention_and_keeps_failed_edits(
    editor: Editor,
) -> None:
    editor.open(JAZZ_CHORUS)
    original = Batch("fifth", "3", Generator("service", "song", "v2"), 2, True)
    editor.presenter.open_objective()
    editor.gateway.inspect_objective.call_args.args[1](
        ObjectiveInspection(original.generator, original)
    )
    view = editor.view.objective
    assert view.count == 2 and view.automatic_review and not view.can_save
    assert "2 performances" in view.saved
    editor.presenter.save_objective()
    editor.gateway.save_objective.assert_not_called()
    editor.presenter.edit_objective(2, False)
    editor.presenter.save_objective()
    editor.presenter.edit_objective(6, True)
    editor.presenter.inspect_request(False)
    editor.gateway.save_objective.call_args.args[3]("Save failed")
    view = editor.view.objective
    assert view.count == 2 and not view.automatic_review
    assert view.saved == original.describe(False)
    assert view.error == "Save failed" and view.can_save


@pytest.mark.parametrize("closing", [True, False])
def test_recovery_during_an_objective_lookup_refreshes_only_an_open_editor(
    editor: Editor, closing: bool
) -> None:
    editor.open(JAZZ_CHORUS)
    editor.presenter.open_objective()
    editor.presenter.recovered(completed_generation(("new",)))
    if closing:
        assert not editor.presenter.request_close()
    editor.gateway.inspect_objective.call_args.args[1](
        ObjectiveInspection(Generator("local", "speech", None), None)
    )
    assert editor.view.closed == closing
    assert editor.gateway.inspect_generation.call_count == (1 if closing else 2)
    assert editor.view.objective.generator == "local · speech"


def test_opening_an_objective_withdraws_manual_price_confirmation(
    editor: Editor,
) -> None:
    editor.offer = Offer(
        "quoted", 2, 90_000_000, None, preview=PREVIEW, confirmation="inspected"
    )
    editor.open(JAZZ_CHORUS)
    editor.presenter.set_cap_cents(9)
    editor.presenter.inspect_request(True)
    assert editor.generation.generate_enabled
    editor.presenter.open_objective()
    editor.gateway.inspect_objective.call_args.args[1](
        ObjectiveInspection(Generator("studio", "song", "o2"), None)
    )
    assert not editor.generation.inspecting
    assert not editor.generation.generate_enabled
    editor.presenter.generate()
    editor.gateway.generate.assert_not_called()


def test_delegate_the_displayed_batch_only_once_and_refresh_both_allowances(
    editor: Editor,
) -> None:
    editor.open(JAZZ_CHORUS)
    editor.presenter.set_cap_cents(20)
    editor.presenter.open_objective()
    draft = Batch("fifth", "3", Generator("studio", "song", None), 4, True)
    offer = Offer(
        "quoted", 2, 90_000_000, None, preview=PREVIEW, confirmation="original"
    )
    batch = BatchOffer("saved", 0, 0, 4, False, offer)
    editor.gateway.inspect_objective.call_args.args[1](
        ObjectiveInspection(draft.generator, draft, batch)
    )
    view = editor.view.objective
    assert view.can_commission and "Delegate" in view.action
    assert "2 performances" in view.authority and "$0.09 maximum" in view.authority
    assert "Request lyrics" in view.preview
    assert "Set the proposed run limits" in view.authority
    assert "Open Request preview" not in view.authority
    editor.presenter.commission()
    editor.presenter.commission()
    assert editor.view.busy
    editor.gateway.delegate_batch.assert_called_once()
    song, consent, saved, _ = editor.gateway.delegate_batch.call_args.args
    assert (song, consent) == (
        SONG,
        DelegationConsent("saved", 3, 200_000_000, "original"),
    )
    editor.offer = replace(
        offer,
        allowance=Allowance(3, 1, 200_000_000, 90_000_000, 0, 110_000_000),
        refusal="Insufficient attempts.",
    )
    saved(completed_generation(("a", "b"), 2))
    refreshed = BatchOffer("saved", 2, 0, 2, True, editor.offer)
    editor.gateway.inspect_objective.call_args.args[1](
        ObjectiveInspection(draft.generator, draft, refreshed)
    )
    view = editor.view.objective
    assert not view.can_commission and "Insufficient attempts" in view.authority
    assert "Set the proposed run limits" not in view.authority
    assert "2 commissioned" in view.authority and "2 remaining" in view.authority
    assert "No work authorized" not in view.saved
    assert not editor.view.busy
    editor.presenter.commission()
    editor.gateway.commission_next.assert_not_called()
    editor.gateway.generate.assert_not_called()


def test_editing_the_terms_withdraws_next_request_until_the_saved_values_are_restored(
    editor: Editor,
) -> None:
    editor.presenter.commission()
    editor.open(JAZZ_CHORUS)
    editor.presenter.commission()
    editor.presenter.open_objective()
    draft = Batch("fifth", "3", Generator("studio", "song", None), 2, False)
    offer = Offer(
        "quoted",
        1,
        70_000_000,
        Allowance(3, 2, 200_000_000, 0, 0, 130_000_000),
        price_basis="estimate",
    )
    batch = BatchOffer("saved", 1, 0, 1, True, offer)
    editor.gateway.inspect_objective.call_args.args[1](
        ObjectiveInspection(draft.generator, draft, batch)
    )
    assert "1 performance · $0.07 estimate" in editor.view.objective.authority
    assert "actual charge may differ" in editor.view.objective.authority
    editor.presenter.edit_objective(3, False)
    assert not editor.view.objective.can_commission
    editor.presenter.commission()
    editor.gateway.commission_next.assert_not_called()
    editor.presenter.edit_objective(2, False)
    assert editor.view.objective.action == "Next request"
    editor.presenter.commission()
    _, key, _, failed = editor.gateway.commission_next.call_args.args
    assert key == "saved"
    assert editor.presenter.request_close() is False
    failed("Missing price")
    assert editor.view.closed
    assert editor.view.objective.error == "Missing price"
    editor.gateway.inspect_objective.assert_called_once()
    editor.gateway.delegate_batch.assert_not_called()


def test_intervention_addresses_the_saved_batch_even_while_editing_a_successor(
    editor: Editor,
) -> None:
    editor.presenter.intervene("pause")
    editor.open(JAZZ_CHORUS)
    editor.presenter.open_objective()
    draft = Batch("fifth", "3", Generator("studio", "song", None), 2, False)
    current = BatchOffer(
        "saved", 1, 0, 1, True, replace(editor.offer, preview=PREVIEW), ("pause",)
    )
    editor.gateway.inspect_objective.call_args.args[1](
        ObjectiveInspection(draft.generator, draft, current)
    )
    editor.presenter.edit_objective(4, True)
    editor.presenter.intervene("resume")
    editor.gateway.intervene.assert_not_called()
    assert editor.view.objective.interventions == ("pause",)
    assert "Delegated input" in editor.view.objective.preview
    assert "Nothing submitted" not in editor.view.objective.preview
    editor.presenter.intervene("pause")
    editor.presenter.intervene("pause")
    assert editor.view.busy
    editor.gateway.intervene.assert_called_once()
    song, key, action, saved, _ = editor.gateway.intervene.call_args.args
    assert (song, key, action) == (SONG, "saved", "pause")
    saved(
        replace(
            current,
            interventions=("resume",),
            offer=replace(editor.offer, refusal="Batch paused."),
        )
    )
    view = editor.view.objective
    assert not editor.view.busy and view.count == 4 and view.automatic_review
    assert "Batch paused" in view.authority and view.interventions == ("resume",)
    editor.presenter.intervene("resume")
    editor.gateway.intervene.call_args.args[-1](
        "Reopen the current production objective."
    )
    assert not editor.view.busy and "Reopen" in editor.view.objective.error
    assert not editor.view.objective.can_commission
    editor.gateway.commission_next.assert_not_called()
