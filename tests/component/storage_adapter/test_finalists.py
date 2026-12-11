from contextlib import nullcontext
from dataclasses import replace
from importlib.resources import files
from sqlite3 import Connection

import pytest

from bible_music.app.take_review.errors import TakeReviewStorageError
from bible_music.domain.finalist_list import FinalistList
from bible_music.domain.rubric_review import ProducerRubric, RubricReview
from bible_music.domain.take import AudioRevisionRef
from bible_music.storage_adapter.finalists import SqliteFinalistStore
from bible_music.storage_adapter.sqlite import (
    initialize_schema,
    migrate,
    write_transaction,
)
from bible_music.storage_adapter.takes import SqliteTakeStore
from bible_music.storage_adapter.wavpack import WavPackCodec

pytestmark = [pytest.mark.component, pytest.mark.q1]


@pytest.fixture
def finalists(connection: Connection) -> SqliteFinalistStore:
    initialize_schema(connection)
    seed_registered_recordings(connection)
    return SqliteFinalistStore(lambda: nullcontext(connection))


def seed_registered_recordings(connection: Connection) -> None:
    with write_transaction(connection):
        connection.executescript("""
            INSERT INTO arrangement_revisions VALUES
                ('arrangement', '1', 'plan', '1', 'edition', 0, 1, '["sing"]');
            INSERT INTO arrangement_placements (
                arrangement_id, arrangement_revision, position, section, voice,
                source_start, source_stop, repeat
            ) VALUES ('arrangement', '1', 0, 'verse', 'lead', 0, 1, 0);
            INSERT INTO registered_takes VALUES
                ('z-first', 'original', 'arrangement', '1'),
                ('a-second', 'original', 'arrangement', '1');
            INSERT INTO take_audio_revisions VALUES
                ('z-first', 'original',
                 '0000000000000000000000000000000000000000000000000000000000000000', X'01'),
                ('a-second', 'original',
                 '0000000000000000000000000000000000000000000000000000000000000000', X'02');
            """)


@pytest.fixture
def rubric() -> ProducerRubric:
    return ProducerRubric("Memorization", "1", "Score clarity of every word.")


def make_review(
    connection: Connection,
    take_id: str,
    rubric: ProducerRubric,
    *,
    score: int | None = 80,
    audio_key: str = "original",
) -> RubricReview:
    audio = AudioRevisionRef(take_id, audio_key)
    takes = SqliteTakeStore(lambda: nullcontext(connection), WavPackCodec())
    take, arrangement = takes.load(audio)
    return RubricReview.create(
        take=take,
        arrangement=arrangement,
        audio_revision=audio,
        rubric=rubric,
        eligible=score is not None,
        score=score,
        reason="Listened for every word.",
        full_mix_heard=True,
        joins_heard=True,
    )


def test_a_new_rubric_review_supersedes_the_earlier_one_for_comparison(
    connection: Connection, finalists: SqliteFinalistStore, rubric: ProducerRubric
) -> None:
    eligible = make_review(connection, "z-first", rubric)
    ineligible = make_review(connection, "z-first", rubric, score=None)

    finalists.save_review(eligible)
    finalists.save_review(ineligible)
    finalists.save_review(eligible)

    assert finalists.current_reviews(eligible.song_passage, rubric) == (ineligible,)
    assert finalists.find_review(eligible.review_id) == eligible


def test_the_saved_keeper_restores_the_list_the_producer_auditioned(
    connection: Connection, finalists: SqliteFinalistStore, rubric: ProducerRubric
) -> None:
    first = make_review(connection, "z-first", rubric)
    second = make_review(connection, "a-second", rubric)
    finalists.save_review(second)
    finalists.save_review(first)
    passage = second.song_passage
    assert finalists.find_keeper(passage) is None

    shown = FinalistList.create(
        passage, rubric, finalists.current_reviews(passage, rubric)
    )
    chosen = shown.choose_keeper(second.audio_revision)
    finalists.save_keeper(chosen)
    with write_transaction(connection):
        connection.executescript("""
            INSERT INTO take_audio_revisions VALUES
                ('a-second', 'repair',
                 '0000000000000000000000000000000000000000000000000000000000000000', X'04');
            INSERT INTO take_audio_repairs (
                take_id, revision, parent_revision, duration_ms, join_cues_ms
            ) VALUES ('a-second', 'repair', 'original', 1000, '[500]');
            """)
    updated = make_review(connection, "a-second", rubric, score=95, audio_key="repair")
    finalists.save_review(updated)

    current = finalists.current_reviews(passage, rubric)
    assert current == (first, second, updated)
    assert FinalistList.create(passage, rubric, current).finalists == (updated, first)
    reopened = SqliteFinalistStore(lambda: nullcontext(connection)).find_keeper(passage)
    assert reopened is not None
    assert reopened.list_id == shown.list_id
    assert reopened.finalists == (first, second)
    assert reopened.keeper == AudioRevisionRef("a-second", "original")


@pytest.mark.parametrize(
    "changed_criteria",
    ["Score articulation of consonants.", "Score the arrangement's musical variety."],
)
def test_a_rubric_revision_keeps_the_same_criteria_across_song_passages(
    connection: Connection,
    finalists: SqliteFinalistStore,
    rubric: ProducerRubric,
    changed_criteria: str,
) -> None:
    first = make_review(connection, "z-first", rubric)
    finalists.save_review(first)
    with write_transaction(connection):
        connection.executescript("""
            INSERT INTO arrangement_revisions VALUES
                ('arrangement', '2', 'plan', '2', 'edition', 0, 1, '["sing"]');
            INSERT INTO arrangement_placements (
                arrangement_id, arrangement_revision, position, section, voice,
                source_start, source_stop, repeat
            ) VALUES ('arrangement', '2', 0, 'verse', 'lead', 0, 1, 0);
            INSERT INTO registered_takes VALUES ('other', 'original', 'arrangement', '2');
            INSERT INTO take_audio_revisions VALUES
                ('other', 'original',
                 '0000000000000000000000000000000000000000000000000000000000000000', X'03');
            """)
    other_rubric = replace(rubric, criteria=changed_criteria)
    other = make_review(connection, "other", other_rubric)

    with pytest.raises(ValueError, match="already has different criteria"):
        finalists.save_review(other)

    assert finalists.list_rubrics(first.song_passage) == (rubric,)
    assert finalists.list_rubrics(other.song_passage) == ()
    assert finalists.find_review(other.review_id) is None
    new_rubric = replace(other_rubric, revision="2")
    revised = replace(other, rubric=new_rubric)
    finalists.save_review(revised)
    assert finalists.list_rubrics(other.song_passage) == (new_rubric,)
    assert finalists.current_reviews(first.song_passage, new_rubric) == ()


def test_a_keeper_can_be_replaced_and_retrying_an_older_choice_is_idempotent(
    connection: Connection, finalists: SqliteFinalistStore, rubric: ProducerRubric
) -> None:
    first = make_review(connection, "z-first", rubric)
    second = make_review(connection, "a-second", rubric)
    finalists.save_review(first)
    finalists.save_review(second)
    passage = second.song_passage
    reviews = (first, second)
    shown = FinalistList.create(passage, rubric, reviews)
    initial = shown.choose_keeper(first.audio_revision)
    finalists.save_keeper(initial)

    with pytest.raises(
        TakeReviewStorageError, match="match the recorded finalist list"
    ):
        finalists.save_keeper(shown.choose_keeper(second.audio_revision))

    updated = FinalistList.create(passage, rubric, reviews).choose_keeper(
        second.audio_revision
    )
    finalists.save_keeper(updated)
    finalists.save_keeper(initial)

    assert finalists.find_keeper(passage) == updated


def test_a_failed_keeper_write_leaves_the_prior_choice_and_can_be_retried(
    connection: Connection, finalists: SqliteFinalistStore, rubric: ProducerRubric
) -> None:
    known = make_review(connection, "z-first", rubric)
    unsaved = make_review(connection, "a-second", rubric)
    passage = known.song_passage
    finalists.save_review(known)
    initial = FinalistList.create(passage, rubric, (known,)).choose_keeper(
        known.audio_revision
    )
    finalists.save_keeper(initial)
    comparison = FinalistList.create(passage, rubric, (known, unsaved))

    with pytest.raises(ValueError, match="Choose a keeper"):
        finalists.save_keeper(comparison)
    selected = comparison.choose_keeper(unsaved.audio_revision)
    with pytest.raises(TakeReviewStorageError, match="Could not save the keeper"):
        finalists.save_keeper(selected)

    assert finalists.find_keeper(passage) == initial
    finalists.save_review(unsaved)
    finalists.save_keeper(selected)
    assert finalists.find_keeper(passage) == selected


def test_a_review_cannot_alter_a_saved_judgment_or_name_a_different_arrangement(
    connection: Connection, finalists: SqliteFinalistStore, rubric: ProducerRubric
) -> None:
    review = make_review(connection, "z-first", rubric)
    finalists.save_review(review)

    with pytest.raises(TakeReviewStorageError, match="different review"):
        finalists.save_review(replace(review, score=90))

    other = make_review(connection, "a-second", rubric)
    wrong_arrangement = replace(other.arrangement_revision, revision="different")
    with pytest.raises(TakeReviewStorageError, match="registered arrangement"):
        finalists.save_review(replace(other, arrangement_revision=wrong_arrangement))

    assert finalists.current_reviews(review.song_passage, rubric) == (review,)


def test_optional_blind_evidence_must_be_for_the_same_audio_and_arrangement(
    connection: Connection, finalists: SqliteFinalistStore, rubric: ProducerRubric
) -> None:
    connection.execute("""
        INSERT INTO take_reviews (
            review_id, take_id, audio_revision, arrangement_id, arrangement_revision,
            listener, evidence_source, outcome, created_at
        ) VALUES ('blind-one', 'z-first', 'original', 'arrangement', '1',
                  'listener', 'FULL_MIX', 'MATCH', '2026-12-11T01:02:03.123456+00:00')
        """)
    matching = replace(
        make_review(connection, "z-first", rubric), blind_review_id="blind-one"
    )
    another_take = replace(
        make_review(connection, "a-second", rubric), blind_review_id="blind-one"
    )

    finalists.save_review(matching)
    with pytest.raises(
        TakeReviewStorageError, match="Could not save the rubric review"
    ):
        finalists.save_review(another_take)

    assert finalists.find_review(matching.review_id) == matching
    assert finalists.find_review(another_take.review_id) is None


def test_upgrade_keeps_the_registration_order_of_existing_takes(
    connection: Connection, rubric: ProducerRubric
) -> None:
    directory = files("bible_music.storage_adapter").joinpath("migrations")
    migrations = sorted(
        (file for file in directory.iterdir() if file.name < "0013_"),
        key=lambda file: file.name,
    )
    migrate(connection, tuple(file.read_text(encoding="utf-8") for file in migrations))
    seed_registered_recordings(connection)

    initialize_schema(connection)
    finalists = SqliteFinalistStore(lambda: nullcontext(connection))
    first = make_review(connection, "z-first", rubric)
    second = make_review(connection, "a-second", rubric)
    finalists.save_review(second)
    finalists.save_review(first)

    assert finalists.current_reviews(first.song_passage, rubric) == (first, second)
