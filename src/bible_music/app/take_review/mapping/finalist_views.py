from bible_music.domain.finalist_list import FinalistList

from ..views import FinalistListView, FinalistView
from .rubric_review_view import to_producer_rubric_view


def to_finalist_list_view(finalists: FinalistList) -> FinalistListView:
    entries = {
        entry.audio_revision: FinalistView(
            entry.review_id,
            entry.audio_revision.take_id,
            entry.audio_revision.revision,
            entry.score,
            entry.reason,
        )
        for entry in finalists.finalists
    }
    return FinalistListView(
        to_producer_rubric_view(finalists.rubric),
        tuple(entries.values()),
        entries[finalists.keeper] if finalists.keeper is not None else None,
    )
