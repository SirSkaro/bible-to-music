from copy import replace
from unittest.mock import Mock

import pytest

from bible_music.desktop_adapter.arrangement_presenter import (
    Allowance,
    Arrangement,
    ArrangementGateway,
    ArrangementPresenter,
    ArrangementVm,
    Brief,
    Direction,
    GenerationConsent,
    GenerationInspection,
    GenerationResult,
    Offer,
    Placement,
)
from tests.fixtures.arrangement_presentations import (
    DELEGATED_BRIEF,
    JAZZ_CHORUS,
    SHARED_REFRAIN,
    completed_generation,
)

pytestmark = [pytest.mark.unit, pytest.mark.q2]

SONG = "Song passage 2"


class Editor:
    def __init__(self) -> None:
        self.gateway = Mock(spec_set=ArrangementGateway)
        self.offer = Offer("free", 1, 0, None)
        self.operations: tuple[GenerationResult, ...] = ()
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
    assert "5 attempts remaining" in editor.view.offer
    assert editor.view.limits_editable
    editor.presenter.generate()
    assert editor.view.busy and not editor.view.generate_enabled
    assert "Generating" in editor.view.generation_status
    editor.presenter.generate()
    editor.gateway.generate.assert_called_once()
    song, approval, limit, saved, _ = editor.gateway.generate.call_args.args
    assert (song, approval, limit) == (SONG, JAZZ_CHORUS, GenerationConsent(5, 0, None))
    editor.offer = Offer("free", 1, 0, Allowance(5, 4, 0, 0, 0, 0))
    saved(completed_generation(("spoken",)))
    assert editor.view.generation_status == "Saved take spoken"
    assert editor.view.generate_enabled and not editor.view.limits_editable
    assert "4 attempts remaining" in editor.view.offer
    editor.presenter.edit(editor.view.directions)
    assert not editor.view.offer
    assert not editor.view.generate_label
    assert not editor.view.generate_enabled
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
    assert editor.view.attempts == 2
    assert (
        editor.view.offer
        == "Insufficient attempts. · 1 spoken performance · $0.00 maximum · 0 attempts remaining\n"
        "Run · $5.00 cap · $1.25 settled · $0.00 calculated · $2.00 reserved · $1.75 available"
    )
    assert not editor.view.generate_enabled
    editor.presenter.generate()
    editor.gateway.generate.assert_not_called()


def test_failed_allowance_refresh_keeps_the_result_and_blocks_another_request(
    editor: Editor,
) -> None:
    editor.offer = Offer(
        "quoted", 1, 45_000_000, None, request_preview="Solo", confirmation="first"
    )
    editor.open(JAZZ_CHORUS)
    editor.presenter.set_cap_cents(5)
    editor.presenter.inspect_request(True)
    editor.presenter.generate()
    editor.presenter.set_attempts(8)
    assert editor.view.attempts == 3
    editor.gateway.inspect_generation.side_effect = (
        lambda song, approval, loaded, failed: failed("Run unavailable.")
    )
    editor.gateway.generate.call_args.args[3](completed_generation(("song",)))
    assert editor.view.generation_status == "Saved take song Run unavailable."
    assert not editor.view.offer
    assert not editor.view.inspecting
    assert not editor.view.request_preview
    assert not editor.view.generate_label
    assert not editor.view.generate_enabled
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
    assert "2 spoken performances" in editor.view.offer
    editor.presenter.set_attempts(1)
    assert not editor.view.generate_enabled
    editor.presenter.set_attempts(2)
    assert editor.view.generate_enabled
    editor.presenter.generate()
    editor.offer = Offer(
        "free", 2, 0, Allowance(2, 0, 0, 0, 0, 0), refusal="Insufficient attempts."
    )
    editor.gateway.generate.call_args.args[3](completed_generation(takes, 2))
    assert editor.view.generation_status == status
    assert not editor.view.generate_enabled


def test_no_usable_audio_after_one_accepted_attempt(editor: Editor) -> None:
    editor.open(JAZZ_CHORUS)
    editor.presenter.generate()
    editor.gateway.generate.call_args.args[3](completed_generation(()))
    assert editor.view.generation_status == "No usable recordings · 1 attempt used"


def test_a_producer_can_resume_the_selected_earlier_operation_even_at_the_attempt_limit(
    editor: Editor,
) -> None:
    partial = replace(
        completed_generation(("one",), 2), pending=1, outstanding=True, can_resume=True
    )
    editor.offer = Offer(
        "free", 1, 0, Allowance(2, 0, 0, 0, 0, 0), refusal="Insufficient attempts."
    )
    editor.operations = (partial,)
    editor.open(JAZZ_CHORUS)
    assert not editor.view.generate_enabled
    (operation,) = editor.view.operations
    assert "1 recording to retrieve" in operation.description
    assert "$1.75 settled" in operation.description
    assert "$3.00 maximum" in operation.description
    assert "original" in operation.description and "revision 3" in operation.description
    assert operation.outstanding
    editor.presenter.resume(0)
    editor.presenter.resume(0)
    assert editor.view.busy
    editor.gateway.resume.assert_called_once()
    run, operation_id, saved, _ = editor.gateway.resume.call_args.args
    assert (run, operation_id) == ("run", "operation")
    result = completed_generation(("one", "two"), 2)
    editor.operations = (result,)
    saved(result)
    assert not editor.view.busy
    assert editor.view.generation_status == "Saved takes one, two"
    editor.presenter.resume(0)
    editor.gateway.resume.assert_called_once()
    editor.gateway.generate.assert_not_called()


def test_pending_work_does_not_claim_the_attempt_was_used_or_the_money_spent() -> None:
    held = replace(
        completed_generation(()),
        status="UNCERTAIN",
        charge_billionths=None,
        held_billionths=2_600_000_000,
        awaiting_results=True,
        outstanding=True,
    )
    assert held.describe() == "Generation pending"
    assert "Acceptance unknown · $2.60 reserved · Awaiting results" in held.description
    refused = replace(
        held,
        status=b"REJECTED".decode(),
        held_billionths=0,
        awaiting_results=False,
        outstanding=False,
    )
    assert refused.describe() == "Generation rejected · reservation released"
    assert "Rejected · reservation released" in refused.description
    assert "0 of 1 recording saved" in refused.description
    failed = replace(completed_generation(()), failures=("Recording expired.",))
    assert "Recording expired." in failed.description
    assert "Recording expired." in failed.describe()
    both = replace(completed_generation((), 2), pending=2, outstanding=True)
    assert "2 recordings to retrieve" in both.description


def test_invalid_selection_cannot_resume_another_operation(editor: Editor) -> None:
    editor.presenter.resume(0)
    pending = replace(
        completed_generation(()), pending=1, outstanding=True, can_resume=True
    )
    editor.offer = Offer(
        "free", 1, 0, Allowance(1, 0, 0, 0, 0, 0), refusal="Insufficient attempts."
    )
    editor.operations = (pending,)
    editor.open(JAZZ_CHORUS)
    editor.presenter.resume(-1)
    editor.presenter.resume(1)
    editor.presenter.resume(2)
    editor.gateway.resume.assert_not_called()


def test_resume_targets_the_selected_request_when_several_are_outstanding(
    editor: Editor,
) -> None:
    first = replace(
        completed_generation(()), pending=1, outstanding=True, can_resume=True
    )
    second = replace(first, operation_id="next")
    editor.offer = Offer(
        "free", 1, 0, Allowance(2, 0, 0, 0, 0, 0), refusal="Insufficient attempts."
    )
    editor.operations = (first, second)
    editor.open(JAZZ_CHORUS)
    editor.presenter.resume(1)
    editor.gateway.resume.assert_called_once()
    assert editor.gateway.resume.call_args.args[:2] == ("run", "next")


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
    assert "Choose another generator. · 1 attempt remaining" in editor.view.offer
    assert not editor.view.generate_enabled
    editor.presenter.generate()
    editor.gateway.generate.assert_not_called()


def test_a_pair_requires_inspection_and_the_full_budget_before_authorization(
    editor: Editor,
) -> None:
    editor.offer = Offer(
        "quoted", 2, 90_000_000, None, request_preview="Pair", confirmation="inspected"
    )
    editor.open(JAZZ_CHORUS)
    assert not editor.view.inspecting
    assert not editor.view.generate_enabled
    assert not editor.view.speech_available
    editor.presenter.set_cap_cents(9)
    assert (
        "Run · $0.09 cap · $0.00 settled · $0.00 calculated · $0.00 reserved · $0.09 available"
        in editor.view.offer
    )
    assert not editor.view.generate_enabled
    editor.presenter.inspect_request(True)
    assert editor.view.generate_enabled
    assert editor.view.generate_label == "Authorize 2 performances · up to $0.09"
    editor.presenter.set_attempts(1)
    assert "Insufficient attempts" in editor.view.offer
    assert not editor.view.generate_enabled
    editor.presenter.set_attempts(2)
    editor.presenter.set_cap_cents(8)
    assert "Insufficient run budget" in editor.view.offer
    assert not editor.view.generate_enabled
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
    assert not editor.view.generate_enabled
    assert editor.view.generation_status == "Price changed."
    assert "$0.095 maximum" in editor.view.offer
    editor.presenter.inspect_request(True)
    assert editor.view.generate_enabled


def test_editing_the_prompt_withdraws_the_inspected_request(editor: Editor) -> None:
    editor.offer = Offer(
        "quoted", 2, 90_000_000, None, request_preview="Pair", confirmation="inspected"
    )
    editor.open(JAZZ_CHORUS)
    editor.presenter.set_cap_cents(9)
    editor.presenter.inspect_request(True)
    assert editor.view.generate_enabled

    editor.presenter.edit(replace(editor.view.directions, prompt="Acoustic guitar"))
    assert not editor.view.inspecting
    assert not editor.view.request_preview
    assert not editor.view.generate_enabled
    editor.presenter.generate()
    editor.gateway.generate.assert_not_called()


def test_a_saved_run_keeps_its_exact_cap_and_outstanding_holds(editor: Editor) -> None:
    saved = Allowance(6, 2, 195_000_000, 45_000_000, 60_000_000, 90_000_000)
    editor.offer = Offer(
        "quoted", 2, 90_000_000, saved, request_preview="Pair", confirmation="last"
    )
    editor.open(JAZZ_CHORUS)
    editor.presenter.set_cap_cents(200)
    editor.presenter.set_attempts(7)
    assert not editor.view.limits_editable and editor.view.attempts == 6
    assert (
        "$0.195 cap · $0.045 settled · $0.00 calculated · $0.06 reserved · $0.09 available"
        in editor.view.offer
    )
    assert not editor.view.generate_enabled
    editor.presenter.inspect_request(True)
    assert editor.view.generate_enabled
    editor.presenter.generate()
    assert editor.gateway.generate.call_args.args[2] == GenerationConsent(
        6, 195_000_000, "last"
    )
    editor.presenter.set_cap_cents(300)
    editor.presenter.inspect_request(False)
    assert editor.view.inspecting and "$0.195 cap" in editor.view.offer


def test_inspection_alone_never_enables_submission(editor: Editor) -> None:
    editor.offer = Offer(
        "inspection only", 1, None, None, refusal="Preview only", request_preview="Solo"
    )
    editor.open(JAZZ_CHORUS)
    editor.presenter.inspect_request(True)
    assert "Maximum unknown" in editor.view.offer
    assert not editor.view.generate_enabled
    editor.presenter.generate()
    editor.gateway.generate.assert_not_called()


def test_a_zero_quote_still_requires_inspection(editor: Editor) -> None:
    editor.offer = Offer(
        "quoted", 1, 0, None, request_preview="Solo", confirmation="zero"
    )
    editor.open(JAZZ_CHORUS)
    assert editor.view.generate_label == "Authorize 1 performance · up to $0.00"
    assert not editor.view.generate_enabled
    editor.presenter.inspect_request(True)
    assert editor.view.generate_enabled
    editor.presenter.generate()
    assert editor.gateway.generate.call_args.args[2] == GenerationConsent(3, 0, "zero")


def test_an_outstanding_request_without_a_recovery_route_stays_visible(
    editor: Editor,
) -> None:
    editor.operations = (
        replace(completed_generation(()), pending=1, outstanding=True),
    )
    editor.open(JAZZ_CHORUS)
    assert "Restore the original generator" in editor.view.operations[0].description
    editor.presenter.resume(0)
    editor.gateway.resume.assert_not_called()


def test_the_producer_inspects_an_estimate_and_can_see_a_later_shortfall(
    editor: Editor,
) -> None:
    basis = b"estimate".decode()
    editor.offer = Offer(
        "quoted",
        1,
        45_000_000,
        None,
        request_preview="Solo",
        confirmation="solo",
        price_basis=basis,
    )
    editor.open(JAZZ_CHORUS)
    editor.presenter.set_cap_cents(5)
    editor.presenter.inspect_request(True)
    assert editor.view.generate_enabled
    assert editor.view.generate_label == "Authorize 1 performance · $0.045 estimate"
    assert "$0.045 estimate" in editor.view.offer
    assert "maximum" not in editor.view.offer
    assert "actual charge may differ" in editor.view.offer
    assert "over budget" not in editor.view.offer
    editor.offer = replace(
        editor.offer,
        refusal="Insufficient run budget.",
        confirmation=None,
        allowance=Allowance(
            3, 2, 50_000_000, 52_000_000, 0, 0, overrun_billionths=2_000_000
        ),
    )
    editor.open(JAZZ_CHORUS)
    assert "$0.002 over budget" in editor.view.offer
    assert not editor.view.generate_enabled
    settled = replace(
        completed_generation(()),
        charge_billionths=52_000_000,
        price_basis=basis,
        price_billionths=45_000_000,
    )
    assert "$0.052 settled" in settled.description
    assert "$0.045 estimate" in settled.description
    accepted = replace(
        settled,
        status=b"ACCEPTED".decode(),
        charge_billionths=None,
        calculated_billionths=45_000_000,
    )
    assert "$0.045 calculated from the estimate" in accepted.description
    assert "reserved" not in accepted.description


def test_one_billionth_changes_what_the_producer_can_authorize(editor: Editor) -> None:
    editor.offer = Offer(
        "quoted",
        1,
        48_000_001,
        Allowance(2, 1, 1_000_000_000, 952_000_000, 0, 48_000_000),
        request_preview="Solo",
        refusal="Insufficient run budget.",
        price_basis="estimate",
    )
    editor.open(JAZZ_CHORUS)
    editor.presenter.inspect_request(True)
    assert "$0.048000001 estimate" in editor.view.offer
    assert "$0.048 available" in editor.view.offer
    assert "Insufficient run budget" in editor.view.offer
    assert not editor.view.generate_enabled
    editor.offer = replace(
        editor.offer,
        refusal="Insufficient run budget.",
        confirmation=None,
        allowance=Allowance(
            2, 1, 1_000_000_000, 1_000_000_001, 0, 0, overrun_billionths=1
        ),
    )
    editor.open(JAZZ_CHORUS)
    assert "$0.000000001 over budget" in editor.view.offer


def test_a_conflicting_zero_receipt_is_visible_alongside_the_original_debit() -> None:
    settled = completed_generation(("one",))
    assert "Conflicting" not in settled.description
    assert "Conflicting" not in settled.describe()
    disputed = replace(settled, disputed_charge_billionths=0)
    assert "$1.75 settled" in disputed.description
    assert "Conflicting receipt of $0.00" in disputed.description
    assert "Conflicting receipt of $0.00" in disputed.describe()
