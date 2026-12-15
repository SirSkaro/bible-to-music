from typing import Protocol

from ..commands import ApproveArrangementCommand, PreviewArrangementCommand
from ..queries import LatestArrangementQuery
from ..views import ArrangementView, LatestArrangementView


class PreviewArrangementPort(Protocol):
    def __call__(self, command: PreviewArrangementCommand) -> ArrangementView: ...


class ApproveArrangementPort(Protocol):
    def __call__(self, command: ApproveArrangementCommand) -> ArrangementView: ...


class LatestArrangementPort(Protocol):
    def __call__(self, query: LatestArrangementQuery) -> LatestArrangementView: ...
