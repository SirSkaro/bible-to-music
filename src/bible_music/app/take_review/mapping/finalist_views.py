from bible_music.domain.finalist_list import (
    FinalistEntry,
    FinalistList,
    KeeperSelection,
)

from ..views import FinalistListView, FinalistView, SavedKeeperView
from .rubric_review_view import to_producer_rubric_view


def to_finalist_list_view(finalists: FinalistList) -> FinalistListView:
    return FinalistListView(
        to_producer_rubric_view(finalists.rubric),
        tuple(_to_finalist_view(entry) for entry in finalists.finalists),
    )


def to_saved_keeper_view(selection: KeeperSelection) -> SavedKeeperView:
    return SavedKeeperView(
        to_finalist_list_view(selection.shortlist), _to_finalist_view(selection.keeper)
    )


def _to_finalist_view(entry: FinalistEntry) -> FinalistView:
    return FinalistView(
        entry.review_id,
        entry.audio_revision.take_id,
        entry.audio_revision.revision,
        entry.score,
        entry.reason,
    )
