"""Requests for read-only take review use cases."""

from dataclasses import dataclass


@dataclass(frozen=True)
class GetSavedTakeReviewQuery:
    review_id: str


@dataclass(frozen=True)
class GetTakeQuery:
    take_id: str
