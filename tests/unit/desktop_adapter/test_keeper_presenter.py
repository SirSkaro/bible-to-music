from unittest.mock import Mock

import pytest

from bible_music.desktop_adapter.take_review_gateway_contract import (
    AudioLoad,
    Finalist,
    FinalistComparison,
    Finalists,
    KeeperGateway,
    KeeperSelection,
    OpenedTake,
    RegisteredTake,
    Rubric,
    RubricJudgment,
    SongPassageReference,
    TakeReviewGateway,
)
from bible_music.desktop_adapter.take_review_presenter import (
    TakeReviewPresenter,
    TakeReviewVm,
)

pytestmark = [pytest.mark.unit, pytest.mark.q2]


def test_keeper_actions_require_their_own_open_passage_and_selected_finalist() -> None:
    take_gateway = Mock(spec_set=TakeReviewGateway)
    gateway = Mock(spec_set=KeeperGateway)
    gateway.keepers_available.return_value = True
    presenter = TakeReviewPresenter(take_gateway, Mock(), keeper_gateway=gateway)
    views: list[TakeReviewVm] = []
    presenter.vm.subscribe(views.append)
    rubric = Rubric("Learn the song", "1", "Clear words")
    judgment = RubricJudgment(rubric, True, 90, "Clear words", True, False, False)
    passage = SongPassageReference("plan", "1", "studio", 0, 2)
    take = RegisteredTake("take", "original", "arrangement", "1", (), passage)
    choose_destination = Mock(return_value="keeper.wav")

    presenter.take_id_edited(take.take_id)
    presenter.open_take()
    take_gateway.open_take.call_args.args[2](
        OpenedTake(take, (), AudioLoad(None, "Missing"))
    )
    assert views[-1].keepers.can_compare
    assert not views[-1].keepers.can_review
    presenter.keepers.record_rubric_review(judgment)
    presenter.keepers.select_finalist(0)
    presenter.keepers.audition_finalist()
    presenter.keepers.choose_keeper()
    presenter.keepers.export_keeper(choose_destination)
    gateway.record_rubric_review.assert_not_called()
    gateway.audition_audio_revision.assert_not_called()
    gateway.choose_keeper.assert_not_called()
    choose_destination.assert_not_called()

    presenter.keepers.compare_finalists(rubric.name, rubric.revision, 3)
    finalist = Finalist("review", "take", "original", 90, "Clear words")
    comparison = FinalistComparison(
        Finalists(rubric, (finalist,), None), KeeperSelection((rubric,), None)
    )
    gateway.compare_finalists.call_args.args[-2](comparison)
    presenter.keepers.select_finalist(0)
    assert views[-1].keepers.can_act_on_finalist
    presenter.take_id_edited("another-song-passage-take")
    assert not views[-1].keepers.can_compare
    assert not views[-1].keepers.can_act_on_finalist
    presenter.keepers.audition_finalist()
    presenter.keepers.choose_keeper()
    presenter.keepers.show_keeper_selection()
    gateway.audition_audio_revision.assert_not_called()
    gateway.choose_keeper.assert_not_called()
    gateway.get_keeper_selection.assert_not_called()

    presenter.open_take()
    take_gateway.open_take.call_args.args[2](
        OpenedTake(
            RegisteredTake(
                "another-song-passage-take",
                "original",
                "other",
                "1",
                (),
                passage._replace(source_start=2, source_stop=4),
            ),
            (),
            AudioLoad(None, "Missing"),
        )
    )
    assert views[-1].keepers.can_compare
    assert views[-1].keepers.finalist_labels == ()
    assert views[-1].keepers.finalist_index is None
