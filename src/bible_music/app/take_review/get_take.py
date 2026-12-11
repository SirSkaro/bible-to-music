from bible_music.domain.take import AudioRevisionRef

from .errors import TakeReviewInputNotFound
from .mapping.take_view import to_take_view
from .ports.outbound import TakeLookup
from .queries import GetTakeQuery
from .views import TakeView


class GetTake:
    def __init__(self, lookup: TakeLookup) -> None:
        self._lookup = lookup

    def __call__(self, query: GetTakeQuery) -> TakeView:
        try:
            take, arrangement = self._lookup.find_take_with_arrangement(query.take_id)
        except KeyError:
            raise TakeReviewInputNotFound(
                f"Take {query.take_id!r} was not found."
            ) from None
        if query.audio_revision is None:
            return to_take_view(take, arrangement)
        reference = AudioRevisionRef(query.take_id, query.audio_revision)
        try:
            selected = take.audio_revision(reference)
        except KeyError:
            raise TakeReviewInputNotFound(
                f"Audio revision {query.audio_revision!r} was not found for take {query.take_id!r}."
            ) from None
        return to_take_view(take, arrangement, selected)
