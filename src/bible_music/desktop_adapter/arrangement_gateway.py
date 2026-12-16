"""Translate between arrangement presentation and the application ports."""

from collections.abc import Callable
from typing import Optional

from bible_music.app.arranging.commands import (
    ApproveArrangementCommand,
    PreviewArrangementCommand,
)
from bible_music.app.arranging.errors import ArrangementStorageError
from bible_music.app.arranging.ports.inbound import (
    ApproveArrangementPort,
    LatestArrangementPort,
    PreviewArrangementPort,
)
from bible_music.app.arranging.queries import LatestArrangementQuery
from bible_music.app.arranging.views import ArrangementView, DirectionView
from bible_music.domain.creative_direction import (
    Authority,
    Direction,
    Latitude,
    ProducerBrief,
)
from bible_music.domain.scripture import SongPassage

from .arrangement_presenter import Arrangement, Brief, Placement
from .arrangement_presenter import Direction as PresentedDirection
from .background import BackgroundGateway


class QtArrangementGateway(BackgroundGateway):
    def __init__(
        self,
        preview: PreviewArrangementPort,
        approve: ApproveArrangementPort,
        latest: LatestArrangementPort,
    ) -> None:
        super().__init__(
            (ValueError, ArrangementStorageError),
            "The arrangement operation failed. See the log for details.",
        )
        self._preview = preview
        self._approve = approve
        self._latest = latest

    def latest(
        self,
        song: SongPassage,
        loaded: Callable[[Optional[Arrangement]], None],
        failed: Callable[[str], None],
    ) -> None:
        def read() -> Optional[Arrangement]:
            latest = self._latest(LatestArrangementQuery(song)).arrangement
            return _present(latest) if latest else None

        self._perform(read, loaded, failed)

    def preview(
        self,
        song: SongPassage,
        brief: Brief,
        proposed: Callable[[Arrangement], None],
        failed: Callable[[str], None],
    ) -> None:
        def preview() -> Arrangement:
            directions = ProducerBrief(
                _direction(brief.structure),
                _direction(brief.genre),
                _direction(brief.prompt),
                Latitude(brief.latitude),
                brief.refrain,
            )
            return _present(self._preview(PreviewArrangementCommand(song, directions)))

        self._perform(preview, proposed, failed)

    def approve(
        self,
        song: SongPassage,
        arrangement_id: str,
        saved: Callable[[Arrangement], None],
        failed: Callable[[str], None],
    ) -> None:
        command = ApproveArrangementCommand(song, arrangement_id)
        self._perform(lambda: _present(self._approve(command)), saved, failed)


def _direction(choice: PresentedDirection) -> Direction:
    return Direction(Authority(choice.authority), choice.text)


def _present_direction(choice: DirectionView) -> PresentedDirection:
    return PresentedDirection(choice.authority, choice.text)


def _present(view: ArrangementView) -> Arrangement:
    brief = view.brief
    return Arrangement(
        view.arrangement_id,
        view.revision,
        view.structure,
        view.genre,
        view.prompt,
        tuple(
            Placement(
                line.section,
                line.voice,
                line.text,
                line.origin,
                line.start,
                line.stop,
                line.overlaps_with,
            )
            for line in view.placements
        ),
        Brief(
            _present_direction(brief.structure),
            _present_direction(brief.genre),
            _present_direction(brief.prompt),
            brief.latitude,
            brief.refrain,
        ),
    )
