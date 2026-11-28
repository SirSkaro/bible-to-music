import sqlite3
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from dataclasses import replace
from pathlib import Path
from threading import Barrier

import pytest

from bible_music.composition import open_saved_take_reviews, open_take_reviews
from bible_music.domain.arrangement import Arrangement
from bible_music.domain.take import AudioRevisionRef, Take
from bible_music.domain.take_review import EvidenceSource, TimingPrecision
from bible_music.take_review.adapters.in_memory import InMemoryTakeReview
from bible_music.take_review.app.commands import SaveTakeReviewCommand
from bible_music.take_review.app.errors import TakeReviewStorageError
from bible_music.take_review.app.get_saved_take_review import SavedTakeReviewNotFound
from bible_music.take_review.app.ports.outbound import TakeReviewLookup
from bible_music.take_review.app.queries import AssessTakeQuery, GetSavedTakeReviewQuery
from bible_music.take_review.app.save_take_review import TakeReviewConflict
from bible_music.take_review.app.views import (
    AuditionWindowView,
    EvidenceSourceView,
    FindingView,
    ObservedWordView,
    TakeReviewView,
    TimingPrecisionView,
)


def test_a_producer_can_reopen_the_saved_review_after_restarting(
    tmp_path: Path, replayed_take: tuple[TakeReviewLookup, AssessTakeQuery]
) -> None:
    database = tmp_path / "production.sqlite3"
    lookup, assessment = replayed_take
    use_cases = open_take_reviews(database, lookup)
    saved = use_cases.save(
        SaveTakeReviewCommand(
            assessment.review_id, assessment.audio_revision, assessment.observation
        )
    )

    reopened = open_saved_take_reviews(database)(
        GetSavedTakeReviewQuery(saved.review_id)
    )

    assert reopened == saved == use_cases.assess(assessment)
    assert reopened.findings == (
        FindingView(
            "with", 12, 0, AuditionWindowView(220, 1100, TimingPrecisionView.INFERRED)
        ),
    )


def test_a_saved_finding_without_timing_survives_reopening(
    tmp_path: Path, replayed_take: tuple[TakeReviewLookup, AssessTakeQuery]
) -> None:
    database = tmp_path / "production.sqlite3"
    lookup, assessment = replayed_take
    words = assessment.observation.words
    untimed_neighbor = replace(
        words[1], timing=None, precision=TimingPrecision.APPROXIMATE
    )
    observation = replace(
        assessment.observation,
        source=EvidenceSource.ISOLATED_VOCAL,
        words=(words[0], untimed_neighbor, *words[2:]),
    )
    command = SaveTakeReviewCommand("untimed", assessment.audio_revision, observation)
    use_cases = open_take_reviews(database, lookup)
    timed = use_cases.save(
        SaveTakeReviewCommand(
            assessment.review_id, assessment.audio_revision, assessment.observation
        )
    )
    saved = use_cases.save(command)

    history = open_saved_take_reviews(database)
    reopened = history(GetSavedTakeReviewQuery(command.review_id))

    assert history(GetSavedTakeReviewQuery(assessment.review_id)) == timed
    assert reopened == saved
    assert reopened.evidence_source is EvidenceSourceView.ISOLATED_VOCAL
    assert reopened.observed_words[1] == ObservedWordView(
        "sing", None, None, TimingPrecisionView.APPROXIMATE
    )
    assert reopened.findings == (FindingView("with", 12, 0, None),)


def test_retry_after_restart_returns_the_original_review_and_preserves_its_evidence(
    tmp_path: Path, replayed_take: tuple[TakeReviewLookup, AssessTakeQuery]
) -> None:
    database = tmp_path / "production.sqlite3"
    lookup, assessment = replayed_take
    command = SaveTakeReviewCommand(
        assessment.review_id, assessment.audio_revision, assessment.observation
    )
    saved = open_take_reviews(database, lookup).save(command)
    reopened = open_take_reviews(database, InMemoryTakeReview({}, {}))
    retry = replace(command, observation=replace(command.observation))

    assert reopened.save(retry) == saved

    different_observation = replace(command.observation, listener="another listener")
    with pytest.raises(TakeReviewConflict, match="already records different evidence"):
        reopened.save(replace(command, observation=different_observation))

    assert reopened.get_saved(GetSavedTakeReviewQuery(command.review_id)) == saved


def test_assessment_and_mismatched_evidence_leave_review_history_empty(
    tmp_path: Path, replayed_take: tuple[TakeReviewLookup, AssessTakeQuery]
) -> None:
    lookup, assessment = replayed_take
    use_cases = open_take_reviews(tmp_path / "production.sqlite3", lookup)
    wrong_revision = replace(assessment.audio_revision, revision="another revision")
    use_cases.assess(assessment)

    with pytest.raises(ValueError, match="different audio revision"):
        use_cases.save(
            SaveTakeReviewCommand(
                assessment.review_id, wrong_revision, assessment.observation
            )
        )

    with pytest.raises(SavedTakeReviewNotFound, match=assessment.review_id):
        use_cases.get_saved(GetSavedTakeReviewQuery(assessment.review_id))


def test_a_failed_save_can_be_retried_with_its_original_id(
    tmp_path: Path, replayed_take: tuple[TakeReviewLookup, AssessTakeQuery]
) -> None:
    database = tmp_path / "production.sqlite3"
    lookup, assessment = replayed_take
    use_cases = open_take_reviews(database, lookup)
    command = SaveTakeReviewCommand(
        assessment.review_id, assessment.audio_revision, assessment.observation
    )
    with closing(sqlite3.connect(database, autocommit=True)) as connection:
        connection.executescript("""
            CREATE TRIGGER refuse_finding BEFORE INSERT ON take_review_findings
            BEGIN SELECT RAISE(ABORT, 'cannot persist finding'); END;
            """)

        with pytest.raises(TakeReviewStorageError, match="Could not save take review"):
            use_cases.save(command)

        with pytest.raises(SavedTakeReviewNotFound, match=assessment.review_id):
            use_cases.get_saved(GetSavedTakeReviewQuery(command.review_id))

        connection.execute("DROP TRIGGER refuse_finding")

    assert use_cases.save(command) == use_cases.assess(assessment)


def test_an_unreadable_review_reports_an_application_storage_error(
    tmp_path: Path, replayed_take: tuple[TakeReviewLookup, AssessTakeQuery]
) -> None:
    database = tmp_path / "production.sqlite3"
    lookup, assessment = replayed_take
    use_cases = open_take_reviews(database, lookup)
    saved = use_cases.save(
        SaveTakeReviewCommand(
            assessment.review_id, assessment.audio_revision, assessment.observation
        )
    )
    with closing(sqlite3.connect(database, autocommit=True)) as connection:
        connection.execute("DROP TABLE take_review_words")

    with pytest.raises(TakeReviewStorageError, match="Could not read take review"):
        use_cases.get_saved(GetSavedTakeReviewQuery(saved.review_id))


class SynchronizedTakeLookup:
    """Let two saves read the same initial history before either can write."""

    def __init__(self, lookup: TakeReviewLookup, barrier: Barrier) -> None:
        self._lookup = lookup
        self._barrier = barrier

    def load(self, audio_revision: AudioRevisionRef) -> tuple[Take, Arrangement]:
        self._barrier.wait()
        return self._lookup.load(audio_revision)


def test_two_saves_with_different_evidence_keep_exactly_one_review(
    tmp_path: Path, replayed_take: tuple[TakeReviewLookup, AssessTakeQuery]
) -> None:
    database = tmp_path / "production.sqlite3"
    lookup, assessment = replayed_take
    concurrent_lookup = SynchronizedTakeLookup(lookup, Barrier(2, timeout=2))
    use_cases = open_take_reviews(database, concurrent_lookup)
    command = SaveTakeReviewCommand(
        assessment.review_id, assessment.audio_revision, assessment.observation
    )
    competing = replace(
        command, observation=replace(command.observation, listener="another listener")
    )

    def attempt(request: SaveTakeReviewCommand) -> TakeReviewView | None:
        try:
            return use_cases.save(request)
        except TakeReviewConflict:
            return None

    with ThreadPoolExecutor(max_workers=2) as workers:
        first = workers.submit(attempt, command)
        second = workers.submit(attempt, competing)
        results = (first.result(), second.result())

    (winner,) = (result for result in results if result is not None)
    assert (
        open_saved_take_reviews(database)(GetSavedTakeReviewQuery(command.review_id))
        == winner
    )
