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
        return to_take_view(
            take,
            arrangement,
            take.original_audio,
            self._lookup.generation_for_take(query.take_id),
        )
