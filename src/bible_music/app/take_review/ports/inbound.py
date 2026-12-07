from typing import Protocol

from ..commands import ListenToTakeCommand
from ..queries import GetSavedTakeReviewQuery, GetTakeQuery
from ..views import TakeReviewView, TakeView


class GetTakePort(Protocol):
    def __call__(self, query: GetTakeQuery) -> TakeView:
        """Read a registered take and its original revision references."""
        ...


class ListenToTakePort(Protocol):
    def __call__(self, command: ListenToTakeCommand) -> TakeReviewView:
        """Listen blind to the exact audio revision and record its review."""
        ...


class GetSavedTakeReviewPort(Protocol):
    def __call__(self, query: GetSavedTakeReviewQuery) -> TakeReviewView:
        """Read the recorded assessment by review ID."""
        ...
