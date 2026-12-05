from typing import Protocol

from ..commands import ListenToTakeCommand, SaveTakeReviewCommand
from ..queries import AssessTakeQuery, GetSavedTakeReviewQuery
from ..views import TakeReviewView


class AssessTakePort(Protocol):
    def __call__(self, query: AssessTakeQuery) -> TakeReviewView:
        """Assess recorded evidence for an exact audio revision."""
        ...


class ListenToTakePort(Protocol):
    def __call__(self, command: ListenToTakeCommand) -> TakeReviewView:
        """Listen blind to the exact audio revision and record its review."""
        ...


class SaveTakeReviewPort(Protocol):
    def __call__(self, command: SaveTakeReviewCommand) -> TakeReviewView:
        """Save an assessment under an immutable review identity."""
        ...


class GetSavedTakeReviewPort(Protocol):
    def __call__(self, query: GetSavedTakeReviewQuery) -> TakeReviewView:
        """Read the recorded assessment by review ID."""
        ...
