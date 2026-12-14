from .mapping.browse_takes_view import to_browse_takes_view
from .ports.outbound import RegisteredTakeCatalog, SongPassageTakeCatalog
from .queries import BrowseExistingTakesQuery, BrowseSongPassageTakesQuery
from .views import BrowseTakesView


class BrowseExistingTakes:
    def __init__(self, catalog: RegisteredTakeCatalog) -> None:
        self._catalog = catalog

    def __call__(self, query: BrowseExistingTakesQuery) -> BrowseTakesView:
        takes = tuple(
            (passage, take_id)
            for passage, take_id in self._catalog.list_registered_takes()
            if passage not in query.saved_song_passages
        )
        return to_browse_takes_view(takes)


class BrowseSongPassageTakes:
    def __init__(self, catalog: SongPassageTakeCatalog) -> None:
        self._catalog = catalog

    def __call__(self, query: BrowseSongPassageTakesQuery) -> BrowseTakesView:
        passage = query.song_passage
        return to_browse_takes_view(
            tuple(
                (passage, take_id)
                for take_id in self._catalog.list_take_ids_for_song_passage(passage)
            )
        )
