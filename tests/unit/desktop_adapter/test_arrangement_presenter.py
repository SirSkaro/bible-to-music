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

pytestmark = [pytest.mark.unit, pytest.mark.q2]


def test_opening_a_song_waits_for_its_latest_approval_before_preview() -> None:
    gateway = Mock(spec_set=ArrangementGateway)
    presenter = ArrangementPresenter(gateway)
    views: list[ArrangementVm] = []
    presenter.vm.subscribe(views.append)
    assert not views[-1].preview_enabled

    presenter.open_song("Song passage 2")
    song, loaded, _ = gateway.latest.call_args.args
    assert song == "Song passage 2"
    assert not views[-1].preview_enabled
    assert not views[-1].approve_enabled

    loaded(None)
    assert views[-1].preview_enabled
    assert not views[-1].approve_enabled
    assert views[-1].description == ""


SONG = "Song passage 2"
APPROVAL = Arrangement(
    "fifth",
    "3",
    "Single terminal chorus",
    "Jazz",
    "  Genre: Jazz\nQuiet.  ",
    (
        Placement("Verse", "Lead", "We sing", "Scripture", 4, 6),
        Placement("Chorus", "All", "with joy.", "Scripture", 6, 8),
    ),
    Brief(
        Direction("Fixed", "Single terminal chorus"),
        Direction("Guided", "Try EDM"),
        Direction("Fixed", "  Genre: Jazz\nQuiet.  "),
        "Wide",
        "",
    ),
)


class Editor:
    def __init__(self) -> None:
        self.gateway = Mock(spec_set=ArrangementGateway)
        self.presenter = ArrangementPresenter[str](self.gateway)
        self.views: list[ArrangementVm] = []
        self.presenter.vm.subscribe(self.views.append)

    @property
    def view(self) -> ArrangementVm:
        return self.views[-1]

    def open(self, approval: Arrangement | None = None) -> None:
        self.presenter.open_song(SONG)
        self.gateway.latest.call_args.args[1](approval)


@pytest.fixture
def editor() -> Editor:
    return Editor()


def test_reopened_approval_distinguishes_original_guidance_from_the_treatment(
    editor: Editor,
) -> None:
    editor.open(APPROVAL)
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


def test_proposal_numbers_the_source_words_repeats_and_simultaneous_voices(
    editor: Editor,
) -> None:
    editor.open()
    editor.presenter.preview()
    song, brief, proposed, _ = editor.gateway.preview.call_args.args
    assert song == SONG
    assert brief == Brief(
        Direction("Delegated"),
        Direction("Delegated"),
        Direction("Delegated"),
        "Balanced",
        "",
    )
    assert not editor.view.preview_enabled
    assert not editor.view.approve_enabled
    proposed(
        replace(
            APPROVAL,
            structure="Repeated Scripture chorus",
            brief=brief,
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
    editor: Editor,
) -> None:
    editor.open(APPROVAL)
    editor.presenter.preview()
    editor.gateway.preview.call_args.args[2](APPROVAL)
    editor.presenter.approve()
    song, arrangement_id, _, failed = editor.gateway.approve.call_args.args
    assert (song, arrangement_id) == (SONG, "fifth")
    assert not editor.view.approve_enabled
    assert not editor.view.preview_enabled
    failed("Could not save.")
    assert editor.view.description == "Could not save."
    assert editor.view.preview_enabled
    assert not editor.view.approve_enabled
    editor.presenter.approve()
    editor.gateway.approve.assert_called_once()

    fresh = replace(APPROVAL, arrangement_id="sixth")
    editor.presenter.preview()
    _, brief, proposed, _ = editor.gateway.preview.call_args.args
    assert brief == APPROVAL.brief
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


def test_editing_a_direction_clears_the_proposal_and_sends_only_active_fields(
    editor: Editor,
) -> None:
    editor.open(APPROVAL)
    editor.presenter.preview()
    editor.gateway.preview.call_args.args[2](APPROVAL)
    editor.presenter.edit(
        replace(
            editor.view.directions,
            structure_authority="Guided",
            guidance="Try a shared refrain",
            genre_authority="Delegated",
            prompt_authority="Delegated",
            refrain="Remember, remember!",
        )
    )
    assert not editor.view.approve_enabled
    assert editor.view.description == ""
    assert not editor.view.genre_enabled
    assert not editor.view.prompt_enabled
    editor.presenter.approve()
    editor.gateway.approve.assert_not_called()
    editor.presenter.preview()
    _, brief, proposed, _ = editor.gateway.preview.call_args.args
    assert brief == Brief(
        Direction("Guided", "Try a shared refrain"),
        Direction("Delegated"),
        Direction("Delegated"),
        "Wide",
        "Remember, remember!",
    )
    proposed(
        replace(
            APPROVAL,
            structure="Shared custom refrain",
            brief=brief,
            placements=(
                Placement("Verse", "Lead", "We sing with joy.", "Scripture", 4, 8),
                Placement(
                    "Refrain",
                    "All",
                    "Remember, remember!",
                    "Custom refrain",
                    None,
                    None,
                ),
            ),
        )
    )
    assert editor.view.description.endswith(
        "2. Refrain · All · Custom refrain\nRemember, remember!"
    )


@pytest.mark.parametrize("operation", ["latest", "preview"])
def test_failed_lookup_or_replacement_removes_the_old_proposal_and_recovers(
    editor: Editor,
    operation: str,
) -> None:
    editor.open(APPROVAL)
    editor.presenter.preview()
    editor.gateway.preview.call_args.args[2](APPROVAL)
    if operation == "latest":
        editor.presenter.open_song("Song passage 3")
        failed = editor.gateway.latest.call_args.args[-1]
    else:
        editor.presenter.preview()
        failed = editor.gateway.preview.call_args.args[-1]
    assert not editor.view.approve_enabled
    assert not editor.view.preview_enabled
    failed("Unavailable.")
    assert editor.view.description == "Unavailable."
    assert not editor.view.approve_enabled
    assert editor.view.preview_enabled
    editor.presenter.preview()
    song, brief, _, _ = editor.gateway.preview.call_args.args
    if operation == "latest":
        assert song == "Song passage 3"
        assert brief == Brief(
            Direction("Delegated"),
            Direction("Delegated"),
            Direction("Delegated"),
            "Balanced",
            "",
        )
    else:
        assert song == SONG
        assert brief == APPROVAL.brief


def test_busy_editor_ignores_other_actions_until_the_operation_finishes(
    editor: Editor,
) -> None:
    editor.presenter.approve()
    editor.presenter.preview()
    editor.gateway.preview.assert_not_called()
    editor.presenter.open_song(SONG)
    editor.presenter.open_song("Song passage 3")
    editor.presenter.edit(replace(editor.view.directions, refrain="Remember!"))
    editor.presenter.preview()
    editor.presenter.approve()
    editor.gateway.latest.assert_called_once()
    editor.gateway.preview.assert_not_called()
    editor.gateway.approve.assert_not_called()
    editor.gateway.latest.call_args.args[1](None)
    assert editor.view.directions.refrain == ""


def test_a_late_subscriber_sees_the_current_read_only_snapshot(editor: Editor) -> None:
    editor.open(APPROVAL)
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
            APPROVAL,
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


def test_requesting_close_during_a_save_waits_for_its_result(editor: Editor) -> None:
    editor.open()
    editor.presenter.preview()
    editor.gateway.preview.call_args.args[2](APPROVAL)
    editor.presenter.approve()
    assert not editor.presenter.request_close()
    assert editor.view.busy
    assert not editor.view.closed
    editor.gateway.approve.call_args.args[2](APPROVAL)
    assert editor.view.closed
    assert editor.presenter.request_close()
