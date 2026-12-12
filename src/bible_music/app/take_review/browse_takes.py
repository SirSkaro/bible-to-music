from .mapping.browse_takes_view import to_browse_takes_view
from .ports.outbound import RegisteredTakeCatalog
from .queries import BrowseTakesQuery
from .views import BrowseTakesView


class BrowseTakes:
    def __init__(self, catalog: RegisteredTakeCatalog) -> None:
        self._catalog = catalog

    def __call__(self, query: BrowseTakesQuery) -> BrowseTakesView:
        takes = tuple(
            (passage, take)
            for passage, take in self._catalog.list_registered_takes()
            if (query.song_passage is None or passage == query.song_passage)
            and passage not in query.exclude_song_passages
        )
        return to_browse_takes_view(takes)
