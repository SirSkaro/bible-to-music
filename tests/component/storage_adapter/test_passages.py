from contextlib import nullcontext
from sqlite3 import Connection

import pytest

from bible_music.app.passage_planning.errors import PassageStorageError
from bible_music.domain.arrangement import ArrangementRevision
from bible_music.domain.passage_plan import (
    BibleEdition,
    PassagePlan,
    PermittedEnding,
    ScriptureWord,
    SongBoundaryPolicy,
    WordEnding,
)
from bible_music.domain.scripture import (
    PassagePlanRevision,
    ScriptureRange,
    SongPassage,
)
from bible_music.storage_adapter.passages import SqlitePassageStore
from bible_music.storage_adapter.sqlite import initialize_schema, write_transaction
from tests.fixtures.verse import seed_verse_arrangement

pytestmark = [pytest.mark.component, pytest.mark.q1]


def _plan(reference: str) -> PassagePlan:
    edition = BibleEdition(
        "synthetic",
        (
            ScriptureWord("Sing;", "1:1", WordEnding.SEMICOLON),
            ScriptureWord("remember.", "1:1", WordEnding.SENTENCE, True),
        ),
    )
    return PassagePlan.create(
        edition,
        ScriptureRange(edition.id, 0, 2),
        reference,
        SongBoundaryPolicy(PermittedEnding.SENTENCE_OR_SEMICOLON),
        frozenset({1}),
        translation="Studio translation",
        pasted_text="1 Sing;\nremember. ",
    )


def test_workspace_reopens_approved_passage_plans_in_activity_order(
    connection: Connection,
) -> None:
    initialize_schema(connection)
    older = _plan("First selection")
    newer = _plan("Second selection")

    writable = SqlitePassageStore(lambda: nullcontext(connection))
    writable.save(older)
    writable.save(newer)
    reopened = SqlitePassageStore(lambda: nullcontext(connection))
    assert reopened.list_passages() == ((newer, frozenset()), (older, frozenset()))


def test_a_keeper_marks_its_exact_song_passage_and_brings_the_source_to_the_top(
    connection: Connection,
) -> None:
    initialize_schema(connection)
    plans = SqlitePassageStore(lambda: nullcontext(connection))
    original = _plan("First selection")
    later = _plan("Later work")
    revision = original.approval.revision
    plans.save(original)

    with write_transaction(connection):
        song = SongPassage(
            PassagePlanRevision(original.plan_id, revision),
            original.approval.song_passages[1].scripture,
        )
        seed_verse_arrangement(
            connection, ArrangementRevision("arrangement", "1"), song, ("remember.",)
        )
        connection.executescript("""
            INSERT INTO registered_takes VALUES ('take', 'original', 'arrangement', '1');
            INSERT INTO take_audio_revisions VALUES (
                'take', 'original',
                '0000000000000000000000000000000000000000000000000000000000000000', X'01'
            );
            INSERT INTO producer_rubrics VALUES ('Memorization', '1', 'Clarity');
            INSERT INTO rubric_reviews (
                review_id, take_id, audio_revision, arrangement_id, arrangement_revision,
                rubric_name, rubric_revision, eligible, score, reason, created_at
            ) VALUES (
                'review', 'take', 'original', 'arrangement', '1',
                'Memorization', '1', 1, 95, 'Clear words.', '2026-12-11T01:02:03.000000+00:00'
            );
            """)
    plans.save(later)

    with write_transaction(connection):
        connection.execute(
            """
            INSERT INTO saved_finalist_lists (
                list_id, plan_id, plan_revision, edition, source_start, source_stop,
                rubric_name, rubric_revision, keeper_review_id
            ) VALUES ('list', ?, ?, 'synthetic', 1, 2, 'Memorization', '1', 'review')
            """,
            (original.plan_id, revision),
        )
        connection.execute("INSERT INTO saved_finalists VALUES ('list', 0, 'review')")

    assert plans.list_passages() == (
        (original, frozenset({ScriptureRange("synthetic", 1, 2)})),
        (later, frozenset()),
    )


@pytest.mark.parametrize(
    "saved_work",
    (
        """
        INSERT INTO registered_takes VALUES ('second', 'original', 'song', '1');
        INSERT INTO take_audio_revisions VALUES (
            'second', 'original',
            '0000000000000000000000000000000000000000000000000000000000000000', X'02'
        );
        """,
        """
        INSERT INTO take_audio_revisions VALUES (
            'first', 'repair',
            '0000000000000000000000000000000000000000000000000000000000000000', X'02'
        );
        INSERT INTO take_audio_repairs (
            take_id, revision, parent_revision, duration_ms, join_cues_ms
        ) VALUES ('first', 'repair', 'original', 1200, '[600]');
        """,
        """
        INSERT INTO take_reviews (
            review_id, take_id, audio_revision, arrangement_id, arrangement_revision,
            listener, evidence_source, outcome, created_at
        ) VALUES (
            'blind', 'first', 'original', 'song', '1', 'listener', 'FULL_MIX',
            'MATCH', '2026-12-11T01:02:03.000000+00:00'
        );
        """,
        """
        INSERT INTO producer_rubrics VALUES ('Memorization', '1', 'Clarity');
        INSERT INTO rubric_reviews (
            review_id, take_id, audio_revision, arrangement_id, arrangement_revision,
            rubric_name, rubric_revision, eligible, score, reason, created_at
        ) VALUES (
            'review', 'first', 'original', 'song', '1',
            'Memorization', '1', 1, 95, 'Clear words.', '2026-12-11T01:02:03.000000+00:00'
        );
        """,
    ),
    ids=("new-take", "repair", "blind-review", "rubric-review"),
)
def test_saved_production_work_updates_the_source_passage_order(
    connection: Connection, saved_work: str
) -> None:
    initialize_schema(connection)
    plans = SqlitePassageStore(lambda: nullcontext(connection))
    original = _plan("First selection")
    later = _plan("Later work")
    plans.save(original)
    with write_transaction(connection):
        song = SongPassage(
            PassagePlanRevision(original.plan_id, original.approval.revision),
            original.approval.song_passages[0].scripture,
        )
        seed_verse_arrangement(
            connection, ArrangementRevision("song", "1"), song, ("Sing;",)
        )
        connection.executescript("""
            INSERT INTO registered_takes VALUES ('first', 'original', 'song', '1');
            INSERT INTO take_audio_revisions VALUES (
                'first', 'original',
                '0000000000000000000000000000000000000000000000000000000000000000', X'01'
            );
            """)
    plans.save(later)

    with write_transaction(connection):
        connection.executescript(saved_work)

    assert plans.list_passages() == ((original, frozenset()), (later, frozenset()))


def test_a_failed_song_passage_insert_leaves_the_workspace_without_a_partial_plan(
    connection: Connection,
) -> None:
    initialize_schema(connection)
    connection.executescript("""
        CREATE TRIGGER reject_song BEFORE INSERT ON planned_song_passages
        WHEN NEW.source_start = 1 BEGIN
            SELECT RAISE(ABORT, 'Cannot write this song passage');
        END;
        """)
    plans = SqlitePassageStore(lambda: nullcontext(connection))

    with pytest.raises(PassageStorageError, match="Could not save the passage plan"):
        plans.save(_plan("First selection"))

    assert plans.list_passages() == ()


def test_listing_passages_reports_an_unreadable_workspace(
    connection: Connection,
) -> None:
    plans = SqlitePassageStore(lambda: nullcontext(connection))

    with pytest.raises(PassageStorageError, match="Could not read saved passage plans"):
        plans.list_passages()


@pytest.mark.parametrize(
    "damage",
    (
        "DELETE FROM planned_song_passages",
        "DELETE FROM planned_song_passages WHERE source_start = 0",
        "UPDATE planned_song_passages SET ending = 'MISSING'",
    ),
    ids=("missing-all", "missing-first", "unknown-ending"),
)
def test_listing_passages_reports_a_damaged_plan(
    connection: Connection,
    damage: str,
) -> None:
    initialize_schema(connection)
    plans = SqlitePassageStore(lambda: nullcontext(connection))
    plans.save(_plan("First selection"))
    connection.execute("PRAGMA ignore_check_constraints = ON")
    connection.execute(damage)

    with pytest.raises(PassageStorageError, match="Could not read saved passage plans"):
        plans.list_passages()


def test_reopening_keeps_the_producer_pin_distinct_from_an_approved_artist_cut(
    connection: Connection,
) -> None:
    initialize_schema(connection)
    edition = BibleEdition(
        "studio",
        (
            ScriptureWord("Sing;", "1:1", WordEnding.SEMICOLON),
            ScriptureWord("listen.", "1:1", WordEnding.SENTENCE),
            ScriptureWord("Remember.", "1:1", WordEnding.SENTENCE, True),
        ),
    )
    approved = PassagePlan.create(
        edition,
        ScriptureRange("studio", 0, 3),
        "Example 1:1",
        SongBoundaryPolicy(PermittedEnding.SENTENCE_OR_SEMICOLON),
        pins=frozenset({1}),
        cuts=frozenset({2}),
        translation="Studio",
        pasted_text="1 Sing; listen. Remember.",
    )

    SqlitePassageStore(lambda: nullcontext(connection)).save(approved)
    reopened = SqlitePassageStore(lambda: nullcontext(connection))
    ((plan, _),) = reopened.list_passages()

    assert plan.pins == {1}
    assert [song.scripture.stop for song in plan.approval.song_passages] == [1, 2, 3]
    assert plan.approval.revision == approved.approval.revision
