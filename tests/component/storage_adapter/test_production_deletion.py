from contextlib import nullcontext
from hashlib import sha256
from pathlib import Path
from sqlite3 import Connection

import pytest

from bible_music.app.passage_planning.errors import (
    PassagePlanNotFound,
    PassageStorageError,
)
from bible_music.app.take_review.errors import (
    TakeAudioUnavailable,
    TakeReviewInputNotFound,
    TakeReviewStorageError,
)
from bible_music.domain.arrangement import ArrangementRevision
from bible_music.domain.production_deletion import DeletionImpact
from bible_music.domain.scripture import (
    PassagePlanRevision,
    ScriptureRange,
    SongPassage,
)
from bible_music.domain.take import AudioRevisionRef
from bible_music.storage_adapter.finalists import SqliteFinalistStore
from bible_music.storage_adapter.passages import SqlitePassageStore
from bible_music.storage_adapter.production_deletion import SqliteProductionDeletion
from bible_music.storage_adapter.recording_storage import SqliteRecordingStorage
from bible_music.storage_adapter.rubric_reviews import SqliteRubricReviewStore
from bible_music.storage_adapter.sqlite import initialize_schema, write_transaction
from bible_music.storage_adapter.take_reviews import SqliteTakeReviewStore
from bible_music.storage_adapter.takes import SqliteTakeStore
from bible_music.storage_adapter.wavpack import WavPackCodec

pytestmark = [pytest.mark.component, pytest.mark.q1]

PLAN = PassagePlanRevision("plan", "current")
PRIOR = PassagePlanRevision("plan", "prior")
SONG = SongPassage(PLAN, ScriptureRange("edition", 0, 1))
PRIOR_SONG = SongPassage(PRIOR, SONG.scripture)
CHORUS = ArrangementRevision("chorus", "2")
PRIOR_CHORUS = ArrangementRevision("chorus", "1")
UNUSED = ArrangementRevision("unsung", "1")
ORIGINAL = AudioRevisionRef("repaired-take", "original")
REPAIR = AudioRevisionRef("repaired-take", "repair")
SHARED = AudioRevisionRef("shared-take", "original")
OLDER = AudioRevisionRef("older-take", "original")


@pytest.fixture
def recording() -> tuple[bytes, bytes]:
    wav = (
        Path(__file__).parents[2] / "fixtures/replays/terminal-chorus/take.wav"
    ).read_bytes()
    return wav, WavPackCodec().encode(wav)


@pytest.fixture
def deletion(
    connection: Connection, recording: tuple[bytes, bytes]
) -> SqliteProductionDeletion:
    initialize_schema(connection)
    wav, packed = recording
    digest = sha256(wav).hexdigest()
    with write_transaction(connection):
        connection.executescript("""
            INSERT INTO passage_plans VALUES
                ('plan', 'current', 'edition', 'Example 1:1', 0, 1, 'SENTENCE', 0,
                 'Studio edition', '1 Sing.', '[ ["Sing.", "Example 1:1", "SENTENCE", true] ]'),
                ('plan', 'prior', 'edition', 'Example 1:1', 0, 1, 'SENTENCE', 0,
                 'Studio edition', '1 Sing.', '[ ["Sing.", "Example 1:1", "SENTENCE", true] ]');
            INSERT INTO planned_song_passages VALUES
                ('plan', 'current', 0, 1, 'SENTENCE', 1, 0),
                ('plan', 'prior', 0, 1, 'SENTENCE', 1, 0);
            INSERT INTO arrangement_revisions VALUES
                ('chorus', '2', 'plan', 'current', 'edition', 0, 1, '["sing"]'),
                ('unsung', '1', 'plan', 'current', 'edition', 0, 1, '["sing"]'),
                ('chorus', '1', 'plan', 'prior', 'edition', 0, 1, '["sing"]');
            INSERT INTO arrangement_placements (
                arrangement_id, arrangement_revision, position, section, voice,
                source_start, source_stop, origin
            ) SELECT arrangement_id, revision, 0, 'verse', 'lead', 0, 1, 'first_use' FROM arrangement_revisions;
            INSERT INTO registered_takes VALUES
                ('repaired-take', 'original', 'chorus', '2'),
                ('shared-take', 'original', 'chorus', '2'),
                ('older-take', 'original', 'chorus', '1');
            """)
        connection.executemany(
            "INSERT INTO take_audio_revisions VALUES (?, ?, ?, ?)",
            (
                (audio.take_id, audio.revision, digest, packed)
                for audio in (ORIGINAL, REPAIR, SHARED, OLDER)
            ),
        )
        connection.executescript("""
            INSERT INTO take_audio_repairs (take_id, revision, parent_revision, duration_ms, join_cues_ms)
            VALUES ('repaired-take', 'repair', 'original', 2500, '[1100]');
            INSERT INTO take_reviews VALUES
                ('blind', 'repaired-take', 'repair', 'chorus', '2', 'Replay', 'FULL_MIX',
                 'MATCH', '2026-01-01T12:30:00.000000+00:00'),
                ('legacy', 'no-registered-take', 'legacy-audio', 'unsung', '1', 'Replay',
                 'FULL_MIX', 'MATCH', '2026-01-01T12:30:00.000000+00:00');
            INSERT INTO producer_rubrics VALUES ('Learn the words', '1', 'Clear words');
            INSERT INTO rubric_reviews (
                review_id, take_id, audio_revision, arrangement_id, arrangement_revision,
                rubric_name, rubric_revision, eligible, score, reason, blind_review_id, created_at
            ) VALUES
                ('repaired-review', 'repaired-take', 'repair', 'chorus', '2',
                 'Learn the words', '1', 1, 80, 'Clear words', 'blind', '2026-01-01T12:30:00.000000+00:00'),
                ('shared-review', 'shared-take', 'original', 'chorus', '2',
                 'Learn the words', '1', 1, 90, 'Clear words', NULL, '2026-01-01T12:30:00.000000+00:00'),
                ('older-review', 'older-take', 'original', 'chorus', '1',
                 'Learn the words', '1', 1, 90, 'Clear words', NULL, '2026-01-01T12:30:00.000000+00:00');
            INSERT INTO saved_finalist_lists (
                list_id, plan_id, plan_revision, edition, source_start, source_stop,
                rubric_name, rubric_revision, keeper_review_id
            ) VALUES
                ('older-list', 'plan', 'prior', 'edition', 0, 1, 'Learn the words', '1', 'older-review'),
                ('current-list', 'plan', 'current', 'edition', 0, 1, 'Learn the words', '1', 'shared-review');
            INSERT INTO saved_finalists VALUES
                ('older-list', 0, 'older-review'), ('current-list', 0, 'shared-review'),
                ('current-list', 1, 'repaired-review');
            """)
    return SqliteProductionDeletion(lambda: nullcontext(connection))


def test_deleting_a_finalist_removes_its_saved_list_and_leaves_shared_audio_listenable(
    connection: Connection,
    deletion: SqliteProductionDeletion,
    recording: tuple[bytes, bytes],
) -> None:
    wav, packed = recording
    takes = SqliteTakeStore(lambda: nullcontext(connection), WavPackCodec())
    finalists = SqliteFinalistStore(lambda: nullcontext(connection))
    reviews = SqliteTakeReviewStore(lambda: nullcontext(connection))
    rubric_reviews = SqliteRubricReviewStore(lambda: nullcontext(connection))
    selected = DeletionImpact(
        ("repaired-take",),
        (ORIGINAL, REPAIR),
        (),
        (CHORUS,),
        ("blind",),
        ("repaired-review",),
        ("current-list",),
        2 * len(packed),
    )

    assert deletion.preview_take_deletion("repaired-take") == selected
    assert takes.read_audio(REPAIR) == wav
    assert deletion.delete_take("repaired-take") == selected

    for audio in (ORIGINAL, REPAIR):
        with pytest.raises(TakeAudioUnavailable):
            takes.read_audio(audio)
    assert finalists.find_keeper(SONG) is None
    assert rubric_reviews.find_review("shared-review") is not None
    assert reviews.find("blind") is None
    _, surviving_arrangement = takes.load(SHARED)
    assert surviving_arrangement.revision == CHORUS
    assert takes.read_audio(SHARED) == wav


def test_deleting_one_plan_revision_preserves_the_older_keepers_exact_recording(
    connection: Connection,
    deletion: SqliteProductionDeletion,
    recording: tuple[bytes, bytes],
) -> None:
    wav, packed = recording
    storage = SqliteRecordingStorage(lambda: nullcontext(connection))
    plans = SqlitePassageStore(lambda: nullcontext(connection))
    finalists = SqliteFinalistStore(lambda: nullcontext(connection))
    takes = SqliteTakeStore(lambda: nullcontext(connection), WavPackCodec())
    legacy = SqliteTakeReviewStore(lambda: nullcontext(connection))
    preview = deletion.preview_passage_plan_deletion(PLAN)

    assert preview.take_ids == ("repaired-take", "shared-take")
    assert preview.audio_revisions == (ORIGINAL, REPAIR, SHARED)
    assert preview.removed_arrangements == (CHORUS, UNUSED)
    assert preview.retained_arrangements == ()
    assert preview.blind_review_ids == ("blind", "legacy")
    assert preview.encoded_recording_bytes_to_remove == 3 * len(packed)
    assert deletion.delete_passage_plan(PLAN) == preview

    ((survivor, keepers),) = plans.list_passages()
    assert survivor.approval is not None and survivor.approval.revision == "prior"
    assert keepers == frozenset((SONG.scripture,))
    assert legacy.find("legacy") is None
    assert storage.read_recording_storage().used_bytes == len(packed)
    saved = finalists.find_keeper_selection(PRIOR_SONG)
    assert saved is not None and saved.keeper.audio_revision == OLDER
    assert takes.read_audio(OLDER) == wav
    assert tuple(item.audio_revision for item in saved.shortlist.finalists) == (OLDER,)


def test_deleting_the_last_take_of_an_arrangement_removes_just_its_exact_revision(
    deletion: SqliteProductionDeletion,
) -> None:
    removed = deletion.delete_take("older-take")

    assert removed.removed_arrangements == (PRIOR_CHORUS,)
    assert removed.retained_arrangements == ()
    assert deletion.preview_passage_plan_deletion(PRIOR).removed_arrangements == ()
    assert deletion.preview_take_deletion("shared-take").retained_arrangements == (
        CHORUS,
    )


def test_failed_deletion_leaves_recordings_and_saved_selections_available(
    connection: Connection,
    deletion: SqliteProductionDeletion,
    recording: tuple[bytes, bytes],
) -> None:
    connection.executescript("""
        CREATE TRIGGER reject_take_deletion BEFORE DELETE ON registered_takes
        BEGIN
            SELECT RAISE(ABORT, 'Test write failure');
        END;
        """)
    before = deletion.preview_passage_plan_deletion(PLAN)

    with pytest.raises(
        TakeReviewStorageError, match="Could not delete production data"
    ):
        deletion.delete_take("repaired-take")
    assert deletion.preview_passage_plan_deletion(PLAN) == before

    with pytest.raises(PassageStorageError, match="Could not delete production data"):
        deletion.delete_passage_plan(PLAN)

    assert deletion.preview_passage_plan_deletion(PLAN) == before
    saved = SqliteFinalistStore(lambda: nullcontext(connection)).find_keeper_selection(
        SONG
    )
    assert saved is not None and saved.keeper.audio_revision == SHARED
    takes = SqliteTakeStore(lambda: nullcontext(connection), WavPackCodec())
    assert takes.read_audio(REPAIR) == recording[0]


def test_deletion_preview_reports_a_missing_take(
    deletion: SqliteProductionDeletion,
) -> None:
    with pytest.raises(TakeReviewInputNotFound, match="unavailable"):
        deletion.preview_take_deletion("missing")


def test_deletion_preview_reports_a_missing_passage_plan_revision(
    deletion: SqliteProductionDeletion,
) -> None:
    with pytest.raises(PassagePlanNotFound, match="unavailable"):
        deletion.preview_passage_plan_deletion(PassagePlanRevision("plan", "unknown"))


def test_deletion_preview_reports_a_storage_read_failure(
    connection: Connection,
) -> None:
    deletion = SqliteProductionDeletion(lambda: nullcontext(connection))
    with pytest.raises(TakeReviewStorageError, match="Could not preview deletion"):
        deletion.preview_take_deletion("take")
    with pytest.raises(PassageStorageError, match="Could not preview deletion"):
        deletion.preview_passage_plan_deletion(PLAN)
