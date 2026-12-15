"""Keep the exact artist proposal visible until the producer approves it."""

from bible_music.domain.arrangement import Arrangement
from bible_music.domain.creative_direction import Treatment

from .commands import ApproveArrangementCommand, PreviewArrangementCommand
from .mapping.arrangement import to_arrangement_view
from .ports.outbound import (
    ArrangementArtist,
    ArrangementReader,
    ArrangementWriter,
    SongWords,
)
from .queries import LatestArrangementQuery
from .views import ArrangementView, LatestArrangementView


class ArrangementPreview:
    def __init__(self) -> None:
        self.pending: Arrangement | None = None


class PreviewArrangement:
    def __init__(
        self, source: SongWords, artist: ArrangementArtist, preview: ArrangementPreview
    ) -> None:
        self._source = source
        self._artist = artist
        self._preview = preview

    def __call__(self, command: PreviewArrangementCommand) -> ArrangementView:
        song, brief = command.song, command.brief
        self._preview.pending = None
        try:
            words = self._source.song_words(song)
        except KeyError as error:
            raise ValueError("This saved song passage is unavailable.") from error
        proposal = self._artist.propose(song, words, brief)
        arrangement = Arrangement.create(
            "1",
            song,
            words,
            proposal.placements,
            Treatment(brief, proposal.structure, proposal.genre, proposal.prompt),
        )
        self._preview.pending = arrangement
        return to_arrangement_view(arrangement)


class ApproveArrangement:
    def __init__(self, writer: ArrangementWriter, preview: ArrangementPreview) -> None:
        self._writer = writer
        self._preview = preview

    def __call__(self, command: ApproveArrangementCommand) -> ArrangementView:
        arrangement = self._preview.pending
        if (
            arrangement is None
            or arrangement.song_passage != command.song
            or arrangement.revision.arrangement_id != command.arrangement_id
        ):
            raise ValueError("Preview this song passage before approval.")
        try:
            self._writer.save_arrangement(arrangement)
        except KeyError as error:
            raise ValueError("This saved song passage is unavailable.") from error
        self._preview.pending = None
        return to_arrangement_view(arrangement)


class LatestArrangement:
    def __init__(self, reader: ArrangementReader) -> None:
        self._reader = reader

    def __call__(self, query: LatestArrangementQuery) -> LatestArrangementView:
        arrangement = self._reader.latest_arrangement(query.song)
        return LatestArrangementView(
            None if arrangement is None else to_arrangement_view(arrangement)
        )
