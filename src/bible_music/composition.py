"""Wire take review use cases for the local workbench."""

from dataclasses import dataclass
from importlib.resources import files
from pathlib import Path

from .storage.sqlite import migrate
from .take_review.adapters.sqlite import SqliteTakeReviewStore
from .take_review.app.get_saved_take_review import GetSavedTakeReview
from .take_review.app.ports.inbound import (
    AssessTakePort,
    GetSavedTakeReviewPort,
    SaveTakeReviewPort,
)
from .take_review.app.ports.outbound import TakeReviewLookup
from .take_review.app.review_take import ReviewTake
from .take_review.app.save_take_review import SaveTakeReview

_MIGRATIONS = ("take_review/adapters/migrations/0001_create_take_reviews.sql",)


@dataclass
class TakeReviewUseCases:
    assess: AssessTakePort
    save: SaveTakeReviewPort
    get_saved: GetSavedTakeReviewPort


def open_take_reviews(database: Path, lookup: TakeReviewLookup) -> TakeReviewUseCases:
    store = _open_review_store(database)
    return TakeReviewUseCases(
        ReviewTake(lookup), SaveTakeReview(lookup, store), GetSavedTakeReview(store)
    )


def open_saved_take_reviews(database: Path) -> GetSavedTakeReviewPort:
    return GetSavedTakeReview(_open_review_store(database))


def _open_review_store(database: Path) -> SqliteTakeReviewStore:
    package = files("bible_music")
    migrate(
        database,
        tuple(
            package.joinpath(path).read_text(encoding="utf-8") for path in _MIGRATIONS
        ),
    )
    return SqliteTakeReviewStore(database)
