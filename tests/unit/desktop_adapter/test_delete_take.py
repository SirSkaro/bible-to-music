from dataclasses import replace
from unittest.mock import Mock

import pytest

from bible_music.desktop_adapter.take_review_gateway_contract import (
    AudioLoad,
    AuditionAudio,
    OpenedTake,
    RegisteredTake,
    SongPassageReference,
    SongPassageTakes,
    TakeReviewGateway,
)
from bible_music.desktop_adapter.take_review_presenter import (
    TakeReviewPresenter,
    TakeReviewVm,
)

pytestmark = [pytest.mark.unit, pytest.mark.q2]


@pytest.fixture
def review() -> tuple[TakeReviewPresenter, Mock, list[TakeReviewVm]]:
    gateway = Mock(spec_set=TakeReviewGateway)
    gateway.listener_available.return_value = True
    presenter = TakeReviewPresenter(
        gateway, Mock(), keeper_gateway=Mock(keepers_available=Mock(return_value=False))
    )
    snapshots: list[TakeReviewVm] = []
    presenter.vm.subscribe(snapshots.append)
    return presenter, gateway, snapshots


def _open_take(presenter: TakeReviewPresenter, gateway: Mock) -> None:
    presenter.take_id_edited("a-take")
    presenter.open_take()
    gateway.open_take.call_args.args[2](
        OpenedTake(
            RegisteredTake(
                "a-take",
                "original",
                "chorus",
                "1",
                (),
                SongPassageReference("plan", "1", "studio", 0, 2),
            ),
            (),
            AudioLoad(AuditionAudio("a-take", "original", b"wav")),
        )
    )


def test_producer_can_remove_production_data_only_for_an_open_take_while_idle(
    review: tuple[TakeReviewPresenter, Mock, list[TakeReviewVm]],
) -> None:
    presenter, gateway, snapshots = review
    confirmation = Mock()
    choose_retention = Mock()
    presenter.delete_take(confirmation)
    presenter.clean_up_song_passage(choose_retention, confirmation)
    _open_take(presenter, gateway)
    assert snapshots[-1].delete_take_enabled
    presenter.take_id_edited("some-other-take")
    assert not snapshots[-1].delete_take_enabled
    presenter.delete_take(confirmation)
    presenter.clean_up_song_passage(choose_retention, confirmation)
    presenter.take_id_edited("a-take")

    presenter.register_repair("", Mock(return_value="repair.wav"))

    assert not snapshots[-1].delete_take_enabled
    presenter.delete_take(confirmation)
    presenter.clean_up_song_passage(choose_retention, confirmation)
    gateway.delete_take.assert_not_called()
    gateway.clean_up_song_passage.assert_not_called()
    choose_retention.assert_not_called()


@pytest.mark.parametrize(
    "other_takes", [(), ("a-prior-take", "another-take")], ids=["last-take", "peers"]
)
def test_deleted_take_and_its_playback_disappear_from_review(
    review: tuple[TakeReviewPresenter, Mock, list[TakeReviewVm]],
    other_takes: tuple[str, ...],
) -> None:
    presenter, gateway, snapshots = review
    catalog_take_id = b"a-take".decode()
    presenter.browse()
    gateway.browse_takes.call_args.args[0](
        (
            SongPassageTakes(
                SongPassageReference("plan", "1", "edition", 0, 4),
                (catalog_take_id, *other_takes),
            ),
            SongPassageTakes(
                SongPassageReference("plan", "1", "edition", 4, 8), ("unrelated-take",)
            ),
        )
    )
    _open_take(presenter, gateway)
    confirmation = Mock(return_value=True)

    presenter.delete_take(confirmation)

    selected, confirm, completed, _ = gateway.delete_take.call_args.args
    assert selected == "a-take"
    assert not snapshots[-1].idle
    assert confirm("Summary", "Details")
    confirmation.assert_called_once_with("Delete take a-take?", "Summary", "Details")
    completed(True)
    view = snapshots[-1]
    assert view.idle and view.status == "Take deleted."
    expected = (
        (other_takes, ("unrelated-take",)) if other_takes else (("unrelated-take",),)
    )
    assert tuple(row.take_ids for row in view.catalog) == expected
    assert not view.take_id
    assert not view.play_take_enabled
    assert not view.delete_take_enabled


def test_canceling_deletion_keeps_the_open_take_available_to_audition(
    review: tuple[TakeReviewPresenter, Mock, list[TakeReviewVm]],
) -> None:
    presenter, gateway, snapshots = review
    _open_take(presenter, gateway)
    presenter.play_take()
    playing = snapshots[-1]
    assert playing.status == "Playing take."

    presenter.delete_take(Mock(return_value=False))
    _, confirm, completed, _ = gateway.delete_take.call_args.args
    assert not confirm("Summary", "Details")
    completed(False)

    assert snapshots[-1] == replace(playing, status="Deletion canceled.")


def test_closing_review_while_preview_loads_skips_the_confirmation(
    review: tuple[TakeReviewPresenter, Mock, list[TakeReviewVm]],
) -> None:
    presenter, gateway, snapshots = review
    _open_take(presenter, gateway)
    confirmation = Mock(return_value=True)

    presenter.delete_take(confirmation)
    _, confirm, engine_finished, _ = gateway.delete_take.call_args.args
    assert not presenter.request_close()

    assert not confirm("Summary", "Details")
    confirmation.assert_not_called()
    engine_finished(False)
    assert snapshots[-1].closed
