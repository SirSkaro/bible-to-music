import sys
from contextlib import nullcontext
from hashlib import sha256
from pathlib import Path
from sqlite3 import Connection
from subprocess import run
from zlib import compress, decompress

import pytest

from bible_music.app.take_review.errors import (
    TakeAudioUnavailable,
    TakeReviewStorageError,
)
from bible_music.domain.arrangement import (
    ArrangementRevision,
    LyricPlacement,
    ScriptureEcho,
    ScriptureUse,
)
from bible_music.domain.scripture import (
    PassagePlanRevision,
    ScriptureRange,
    SongPassage,
)
from bible_music.domain.take import AudioRevision, AudioRevisionRef, Take
from bible_music.storage_adapter.arrangements import SqliteArrangementStore
from bible_music.storage_adapter.sqlite import initialize_schema, write_transaction
from bible_music.storage_adapter.takes import SqliteTakeStore
from bible_music.storage_adapter.wavpack import WavPackCodec
from tests.fixtures.treatments import REPEATED_CHORUS

pytestmark = [pytest.mark.component, pytest.mark.q1]

WAV_DIGEST = "7e050a083c9b5ba155d2826f084f0886ca7f80cb500fcb84aa2cf5b5fc483fc8"


@pytest.fixture
def recorded_wav() -> bytes:
    return (
        Path(__file__).parents[2] / "fixtures/replays/repeated-chorus/take.wav"
    ).read_bytes()


def register_take(
    connection: Connection,
    take_id: str,
    audio_revision: str,
    arrangement_revision: str,
    wav: bytes,
) -> None:
    with write_transaction(connection):
        connection.execute(
            "INSERT INTO registered_takes VALUES (?, ?, 'joy', ?)",
            (take_id, audio_revision, arrangement_revision),
        )
        connection.execute(
            """
            INSERT INTO take_audio_revisions (take_id, revision, sha256, payload)
            VALUES (?, ?, ?, ?)
            """,
            (take_id, audio_revision, WAV_DIGEST, WavPackCodec().encode(wav)),
        )


@pytest.fixture
def arranged_connection(connection: Connection) -> Connection:
    initialize_schema(connection)
    connection.executescript(
        """
        INSERT INTO arrangement_revisions VALUES
            ('joy', '1', 'source', '2', 'synthetic-1', 5, 8, '["sing", "for", "joy"]',
             'DELEGATED', '', 'FIXED', 'Folk', 'DELEGATED', '', 'BALANCED', '',
             'VERSE', 'Folk', 'Sing gently.'),
            ('joy', '2', 'source', '3', 'synthetic-1', 5, 8, '["sing", "with", "joy"]',
             'DELEGATED', '', 'FIXED', 'Acoustic folk', 'GUIDED', 'Keep the words clear.',
             'BALANCED', '', 'REPEATED', 'Acoustic folk', 'Repeat the chorus in harmony.');
        INSERT INTO arrangement_placements (
            arrangement_id, arrangement_revision, position, section, voice,
            source_start, source_stop, origin
        ) VALUES
            ('joy', '1', 0, 'verse', 'lead', 5, 8, 'first_use'),
            ('joy', '2', 2, 'chorus', 'harmony', 7, 8, 'repeat'),
            ('joy', '2', 0, 'verse', 'lead', 5, 7, 'first_use'),
            ('joy', '2', 1, 'chorus', 'lead', 7, 8, 'first_use');
        """
    )
    return connection


@pytest.fixture
def store(arranged_connection: Connection, recorded_wav: bytes) -> SqliteTakeStore:
    register_take(arranged_connection, "first", "audio-one", "2", recorded_wav)
    return SqliteTakeStore(lambda: nullcontext(arranged_connection), WavPackCodec())


def test_registered_take_reopens_with_its_exact_arrangement_and_wav(
    store: SqliteTakeStore,
    recorded_wav: bytes,
) -> None:
    audio = AudioRevisionRef("first", "audio-one")
    take, arrangement = store.load(audio)

    assert store.find_take_with_arrangement("first") == (take, arrangement)
    assert take.original_audio == AudioRevision(audio, WAV_DIGEST)
    assert take.arrangement_revision == ArrangementRevision("joy", "2")
    assert arrangement.revision == take.arrangement_revision
    assert arrangement.song_passage == SongPassage(
        PassagePlanRevision("source", "3"), ScriptureRange("synthetic-1", 5, 8)
    )
    assert arrangement.scripture_words == ("sing", "with", "joy")
    chorus = ScriptureRange("synthetic-1", 7, 8)
    assert arrangement.placements == (
        LyricPlacement("verse", "lead", ScriptureRange("synthetic-1", 5, 7)),
        LyricPlacement("chorus", "lead", chorus),
        LyricPlacement("chorus", "harmony", chorus, origin=ScriptureUse.REPEAT),
    )
    assert store.read_audio(audio) == recorded_wav


def test_a_take_has_a_treatment_even_without_a_saved_approval(
    arranged_connection: Connection, store: SqliteTakeStore
) -> None:
    approvals = SqliteArrangementStore(lambda: nullcontext(arranged_connection))
    _, arrangement = store.load(AudioRevisionRef("first", "audio-one"))

    assert arrangement.treatment == REPEATED_CHORUS
    assert approvals.latest_arrangement(arrangement.song_passage) is None


def test_registered_arrangement_restores_its_echo_and_overlap(
    arranged_connection: Connection, store: SqliteTakeStore
) -> None:
    arranged_connection.executescript("""
        UPDATE arrangement_revisions SET structure = 'TERMINAL', prompt = 'Echo the final word.'
        WHERE arrangement_id = 'joy' AND revision = '2';
        UPDATE arrangement_placements SET origin = 'echo', echo_of = 1, overlaps_with = 1
        WHERE arrangement_id = 'joy' AND arrangement_revision = '2' AND position = 2
        """)

    _, arrangement = store.load(AudioRevisionRef("first", "audio-one"))

    assert arrangement.placements[2] == LyricPlacement(
        "chorus",
        "harmony",
        ScriptureRange("synthetic-1", 7, 8),
        origin=ScriptureEcho(1),
        overlaps_with=1,
    )


def test_new_registration_stores_a_smaller_payload_and_restores_the_exact_wav(
    connection: Connection, store: SqliteTakeStore, recorded_wav: bytes
) -> None:
    metadata = b"JUNK\x04\x00\x00\x00note"
    trailer = b"JUNK\x04\x00\x00\x00tail"
    riff_size = (len(recorded_wav) - 8 + len(metadata) + len(trailer)).to_bytes(
        4, "little"
    )
    wav = b"RIFF" + riff_size + b"WAVE" + metadata + recorded_wav[12:] + trailer
    take = Take.create(ArrangementRevision("joy", "2"), sha256(wav).hexdigest())
    audio = take.original_audio.ref

    store.register_take(take, wav)

    reopened, _ = store.load(audio)
    assert reopened == take
    assert store.read_audio(audio) == wav
    (payload,) = connection.execute(
        "SELECT payload FROM take_audio_revisions WHERE take_id = ? AND revision = ?",
        (audio.take_id, audio.revision),
    ).fetchone()
    assert payload.startswith(b"wvpk")
    assert len(payload) < len(wav)
    venv_decoder = Path(sys.executable).with_name("wvunpack")
    decoder = str(venv_decoder) if venv_decoder.is_file() else "wvunpack"
    summary = run([decoder, "-s", "-"], input=payload, capture_output=True, check=True)
    assert b"lossless, very high, extra-1" in summary.stdout


def test_another_codec_can_store_and_reopen_an_exact_audio_revision(
    arranged_connection: Connection, recorded_wav: bytes
) -> None:
    class TestCodec:
        def encode(self, wav: bytes) -> bytes:
            return compress(wav)

        def decode(self, payload: bytes) -> bytes:
            return decompress(payload)

    take = Take.create(ArrangementRevision("joy", "2"), WAV_DIGEST)
    audio = take.original_audio.ref
    writer = SqliteTakeStore(lambda: nullcontext(arranged_connection), TestCodec())
    reader = SqliteTakeStore(lambda: nullcontext(arranged_connection), TestCodec())

    writer.register_take(take, recorded_wav)

    assert reader.read_audio(audio) == recorded_wav


def test_registration_does_not_replace_an_existing_take(
    store: SqliteTakeStore, recorded_wav: bytes
) -> None:
    take, _ = store.find_take_with_arrangement("first")

    with pytest.raises(TakeReviewStorageError, match="Could not register take 'first'"):
        store.register_take(take, recorded_wav)

    assert store.read_audio(take.original_audio.ref) == recorded_wav


def test_failed_audio_insert_rolls_back_the_take_and_allows_retry(
    connection: Connection, store: SqliteTakeStore, recorded_wav: bytes
) -> None:
    take = Take.create(ArrangementRevision("joy", "2"), WAV_DIGEST)
    connection.executescript("""
        CREATE TRIGGER reject_audio BEFORE INSERT ON take_audio_revisions
        BEGIN SELECT RAISE(ABORT, 'cannot store audio'); END;
        """)

    with pytest.raises(TakeReviewStorageError, match="Could not register take"):
        store.register_take(take, recorded_wav)

    connection.execute("DROP TRIGGER reject_audio")
    store.register_take(take, recorded_wav)
    assert store.read_audio(take.original_audio.ref) == recorded_wav


def test_take_lookup_reports_an_unknown_id(store: SqliteTakeStore) -> None:
    with pytest.raises(KeyError, match="missing"):
        store.find_take_with_arrangement("missing")


def test_browsing_lists_takes_by_the_passage_of_their_exact_arrangement_revision(
    connection: Connection, store: SqliteTakeStore, recorded_wav: bytes
) -> None:
    register_take(connection, "second", "audio-two", "2", recorded_wav)
    register_take(connection, "earlier-plan", "audio-old", "1", recorded_wav)
    connection.execute("PRAGMA query_only = ON")

    earlier = SongPassage(
        PassagePlanRevision("source", "2"), ScriptureRange("synthetic-1", 5, 8)
    )
    current = SongPassage(
        PassagePlanRevision("source", "3"), ScriptureRange("synthetic-1", 5, 8)
    )
    assert store.list_registered_takes() == (
        (earlier, "earlier-plan"),
        (current, "first"),
        (current, "second"),
    )
    assert store.list_take_ids_for_song_passage(earlier) == ("earlier-plan",)
    assert store.list_take_ids_for_song_passage(current) == ("first", "second")
    other_edition = SongPassage(
        current.plan_revision, ScriptureRange("synthetic-2", 5, 8)
    )
    other_range = SongPassage(
        current.plan_revision, ScriptureRange("synthetic-1", 5, 9)
    )
    assert store.list_take_ids_for_song_passage(other_edition) == ()
    assert store.list_take_ids_for_song_passage(other_range) == ()


@pytest.mark.parametrize(
    "audio",
    [AudioRevisionRef("first", "audio-two"), AudioRevisionRef("second", "audio-one")],
)
def test_take_lookup_requires_both_take_identity_and_audio_revision(
    store: SqliteTakeStore, audio: AudioRevisionRef
) -> None:
    with pytest.raises(KeyError):
        store.load(audio)

    with pytest.raises(TakeAudioUnavailable, match="WAV unavailable"):
        store.read_audio(audio)


def test_repair_reopens_both_exact_recordings_and_the_join_cues(
    store: SqliteTakeStore, recorded_wav: bytes
) -> None:
    original_ref = AudioRevisionRef("first", "audio-one")
    take, arrangement = store.load(original_ref)
    repaired_wav = (
        Path(__file__).parents[2] / "fixtures/replays/terminal-chorus/take.wav"
    ).read_bytes()
    repaired = take.record_repair(
        original_ref, sha256(repaired_wav).hexdigest(), 2_000, (100, 200)
    )
    repair = repaired.revisions[-1]

    store.record_repair(repair, repaired_wav)

    assert store.load(repair.ref) == (repaired, arrangement)
    assert store.load(original_ref) == (repaired, arrangement)
    assert store.find_take_with_arrangement("first") == (repaired, arrangement)
    assert store.list_registered_takes() == ((arrangement.song_passage, "first"),)
    assert store.read_audio(repair.ref) == repaired_wav
    assert store.read_audio(original_ref) == recorded_wav


def test_repair_metadata_failure_rolls_back_the_recording_and_allows_retry(
    connection: Connection, store: SqliteTakeStore, recorded_wav: bytes
) -> None:
    original = AudioRevisionRef("first", "audio-one")
    take, arrangement = store.load(original)
    repaired = take.record_repair(original, WAV_DIGEST, 2_850, (100, 200))
    repair = repaired.revisions[-1]
    connection.executescript("""
        CREATE TRIGGER reject_repair BEFORE INSERT ON take_audio_repairs
        BEGIN SELECT RAISE(ABORT, 'cannot store repair metadata'); END;
        """)

    with pytest.raises(TakeReviewStorageError, match="Could not record repair"):
        store.record_repair(repair, recorded_wav)

    assert store.load(original) == (take, arrangement)
    with pytest.raises(TakeAudioUnavailable, match="WAV unavailable"):
        store.read_audio(repair.ref)

    connection.execute("DROP TRIGGER reject_repair")
    store.record_repair(repair, recorded_wav)
    assert store.load(repair.ref) == (repaired, arrangement)
    assert store.read_audio(repair.ref) == recorded_wav


def test_independent_repairs_append_to_the_same_take_and_preserve_each_parent(
    store: SqliteTakeStore, recorded_wav: bytes
) -> None:
    original = AudioRevisionRef("first", "audio-one")
    take, _ = store.load(original)
    first_branch = take.record_repair(original, WAV_DIGEST, 2_850, (100,))
    first = first_branch.revisions[-1]
    sibling = take.record_repair(original, WAV_DIGEST, 2_850, (200,)).revisions[-1]
    second = first_branch.record_repair(first.ref, WAV_DIGEST, 2_850, (300,)).revisions[
        -1
    ]

    with pytest.raises(TakeReviewStorageError, match="repair parent is unavailable"):
        store.record_repair(second, recorded_wav)

    store.record_repair(first, recorded_wav)
    store.record_repair(sibling, recorded_wav)
    store.record_repair(second, recorded_wav)

    reopened, _ = store.load(second.ref)
    assert reopened.revisions == (take.original_audio, first, sibling, second)


@pytest.mark.parametrize("performance", ["terminal-chorus", "overlapping-vocals"])
def test_audio_read_rejects_wav_bytes_that_no_longer_match_the_digest(
    connection: Connection, store: SqliteTakeStore, performance: str
) -> None:
    different_wav = (
        Path(__file__).parents[2] / "fixtures/replays" / performance / "take.wav"
    ).read_bytes()
    connection.execute(
        "UPDATE take_audio_revisions SET payload = ?",
        (WavPackCodec().encode(different_wav),),
    )

    with pytest.raises(TakeAudioUnavailable, match="WAV unavailable"):
        store.read_audio(AudioRevisionRef("first", "audio-one"))


def test_audio_read_rejects_a_corrupt_compressed_payload(
    connection: Connection, store: SqliteTakeStore
) -> None:
    connection.execute("UPDATE take_audio_revisions SET payload = ?", (b"corrupt",))

    with pytest.raises(TakeAudioUnavailable, match="WAV unavailable"):
        store.read_audio(AudioRevisionRef("first", "audio-one"))


def test_take_lookup_reports_a_missing_arrangement_revision(
    connection: Connection, store: SqliteTakeStore
) -> None:
    connection.execute("PRAGMA foreign_keys = OFF")
    connection.execute("UPDATE registered_takes SET arrangement_revision = 'missing'")

    with pytest.raises(KeyError, match="missing"):
        store.load(AudioRevisionRef("first", "audio-one"))


def test_reconstituting_an_arrangement_checks_scripture_coverage(
    connection: Connection, store: SqliteTakeStore
) -> None:
    connection.execute(
        """
        DELETE FROM arrangement_placements
        WHERE arrangement_id = 'joy' AND arrangement_revision = '2' AND position = 0
        """
    )

    with pytest.raises(ValueError, match="cover the complete song passage"):
        store.load(AudioRevisionRef("first", "audio-one"))
