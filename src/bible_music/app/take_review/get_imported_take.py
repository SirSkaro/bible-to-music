from .errors import TakeReviewInputNotFound
from .mapping.imported_take_view import to_imported_take_view
from .ports.outbound import ImportedTakeLookup
from .queries import GetImportedTakeQuery
from .views import ImportedTakeView


class GetImportedTake:
    def __init__(self, lookup: ImportedTakeLookup) -> None:
        self._lookup = lookup

    def __call__(self, query: GetImportedTakeQuery) -> ImportedTakeView:
        try:
            take = self._lookup.find_take(query.take_id)
        except KeyError:
            raise TakeReviewInputNotFound(
                f"Imported take {query.take_id!r} was not found."
            ) from None
        return to_imported_take_view(take)
