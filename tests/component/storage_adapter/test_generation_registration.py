"""Registration preserves the original take for each reported performance."""

from contextlib import nullcontext
from dataclasses import replace
from hashlib import sha256
from pathlib import Path
from sqlite3 import Connection

import pytest

from bible_music.app.generation.errors import RegistrationFailed
from bible_music.app.take_review.errors import TakeReviewStorageError
from bible_music.domain.generation_progress import GenerationReport
from bible_music.domain.generation_request import GeneratedPerformance
from bible_music.domain.production_run import (
    Evidence,
    Generation,
    GenerationQuote,
    RequestPrice,
    RunLimits,
    Status,
)
from bible_music.domain.take import Take
from bible_music.domain.take_review import (
    EvidenceSource,
    ListenerObservation,
    TakeReview,
)
from bible_music.domain.usd import USD
from bible_music.storage_adapter.arrangements import SqliteArrangementStore
from bible_music.storage_adapter.take_reviews import SqliteTakeReviewStore
from bible_music.storage_adapter.takes import SqliteTakeStore
from bible_music.storage_adapter.wavpack import WavPackCodec
from tests.fixtures.approved_song import (
    SONG,
    TERMINAL,
    ledger_for_approval,
    rendered,
)
from tests.fixtures.money import dollars

pytestmark = [pytest.mark.component, pytest.mark.q1]


@pytest.fixture
def wav() -> bytes:
    return (
        Path(__file__).parents[2] / "fixtures/replays/terminal-chorus/take.wav"
    ).read_bytes()


def test_registration_links_only_the_requested_revision_even_after_another_approval(
    connection: Connection, wav: bytes
) -> None:
    third = replace(TERMINAL, revision=replace(TERMINAL.revision, revision="3"))
    fourth = replace(TERMINAL, revision=replace(TERMINAL.revision, revision="4"))
    ledger = ledger_for_approval(connection, third)
    request = rendered(third)
    run = ledger.admit(
        GenerationQuote(request, Generation(SONG, 1), RequestPrice(USD(0))),
        RunLimits(USD(0), 2, 0),
        "one",
    )
    store = SqliteArrangementStore(lambda: nullcontext(connection))
    store.save_arrangement(fourth)
    ledger.record_progress(
        run.run_id, "one", GenerationReport(Evidence(Status.ACCEPTED), ("local",))
    )
    takes = SqliteTakeStore(lambda: nullcontext(connection), WavPackCodec())
    wrong = Take.create(fourth.revision, sha256(wav).hexdigest())
    with pytest.raises(RegistrationFailed, match="No matching generation slot"):
        takes.register_generated_take(
            run.run_id, "one", wrong, GeneratedPerformance("local", wav)
        )
    assert takes.list_take_ids_for_song_passage(SONG) == ()
    take = Take.create(third.revision, sha256(wav).hexdigest())
    takes.register_generated_take(
        run.run_id, "one", take, GeneratedPerformance("local", wav)
    )
    reopened = SqliteTakeStore(lambda: nullcontext(connection), WavPackCodec())
    assert reopened.load(take.original_audio.ref) == (take, third)
    assert reopened.generation_for_take(take.original_audio.ref.take_id) == (
        run.run_id,
        "one",
        request,
    )
    assert store.latest_arrangement(SONG) == fourth


def test_damaged_generation_input_is_reported_instead_of_an_absent_request(
    connection: Connection, wav: bytes
) -> None:
    ledger = ledger_for_approval(connection)
    run = ledger.admit(
        GenerationQuote(rendered(), Generation(SONG, 1), RequestPrice(USD(0))),
        RunLimits(USD(0), 1, 0),
        "one",
    )
    ledger.record_progress(
        run.run_id, "one", GenerationReport(Evidence(Status.ACCEPTED), ("local",))
    )
    takes = SqliteTakeStore(lambda: nullcontext(connection), WavPackCodec())
    take = Take.create(TERMINAL.revision, sha256(wav).hexdigest())
    takes.register_generated_take(
        run.run_id, "one", take, GeneratedPerformance("local", wav)
    )
    connection.execute("UPDATE generation_requests SET lyrics = ''")
    with pytest.raises(
        TakeReviewStorageError, match="Could not read the generation request"
    ):
        takes.generation_for_take(take.original_audio.ref.take_id)


def test_reprocessing_results_in_reverse_order_preserves_both_originals(
    connection: Connection, wav: bytes
) -> None:
    ledger = ledger_for_approval(connection)
    request = rendered()
    run = ledger.admit(
        GenerationQuote(request, Generation(SONG, 2), RequestPrice(USD(0))),
        RunLimits(USD(0), 3, 0),
        "pair",
    )

    def register(result: str) -> str:
        takes = SqliteTakeStore(lambda: nullcontext(connection), WavPackCodec())
        take = Take.create(TERMINAL.revision, sha256(wav).hexdigest())
        return takes.register_generated_take(
            run.run_id, "pair", take, GeneratedPerformance(result, wav)
        )

    with pytest.raises(RegistrationFailed, match="No matching generation slot"):
        register("a")
    ledger.record_progress(
        run.run_id, "pair", GenerationReport(Evidence(Status.ACCEPTED), ("a", "b"))
    )
    with pytest.raises(RegistrationFailed, match="No matching generation slot"):
        register("unreported")
    first = register("a")
    second = register("b")
    assert first != second
    ledger.record(run.run_id, "pair", Evidence(Status.SETTLED, charge=USD(0)))

    class UnexpectedCodec:
        def encode(self, wav: bytes) -> bytes:
            raise AssertionError("Replaying a saved result should skip encoding.")

        def decode(self, payload: bytes) -> bytes:
            raise AssertionError("Replaying a saved result should skip decoding.")

    replay = SqliteTakeStore(lambda: nullcontext(connection), UnexpectedCodec())
    assert (
        replay.register_generated_take(
            run.run_id,
            "pair",
            Take.create(TERMINAL.revision, sha256(wav).hexdigest()),
            GeneratedPerformance("b", wav),
        )
        == second
    )
    assert register("a") == first
    with pytest.raises(RegistrationFailed, match="No matching generation slot"):
        register("extra")
    takes = SqliteTakeStore(lambda: nullcontext(connection), WavPackCodec())
    assert set(takes.list_take_ids_for_song_passage(SONG)) == {first, second}
    for identity in (first, second):
        assert takes.generation_for_take(identity) == (run.run_id, "pair", request)


def test_the_same_result_name_in_two_operations_identifies_distinct_takes(
    connection: Connection, wav: bytes
) -> None:
    ledger = ledger_for_approval(connection)
    quote = GenerationQuote(rendered(), Generation(SONG, 1), RequestPrice(USD(0)))
    limits = RunLimits(USD(0), 2, 0)
    takes = SqliteTakeStore(lambda: nullcontext(connection), WavPackCodec())

    def generate(operation: str) -> str:
        run = ledger.admit(quote, limits, operation)
        ledger.record_progress(
            run.run_id, operation, GenerationReport(Evidence(Status.ACCEPTED), ("a",))
        )
        take = Take.create(TERMINAL.revision, sha256(wav).hexdigest())
        return takes.register_generated_take(
            run.run_id, operation, take, GeneratedPerformance("a", wav)
        )

    assert generate("first") != generate("another")


@pytest.mark.parametrize(
    ("constraint", "restore", "message"),
    [
        (
            "PRAGMA max_page_count = 1",
            "PRAGMA max_page_count = 10000",
            "Free disk space",
        ),
        (
            "PRAGMA query_only = ON",
            "PRAGMA query_only = OFF",
            "Could not register take",
        ),
        (
            """CREATE TRIGGER reject_audio BEFORE INSERT ON take_audio_revisions
             BEGIN SELECT RAISE(ABORT, 'Test write failure'); END""",
            "DROP TRIGGER reject_audio",
            "Could not register take",
        ),
    ],
    ids=["full-disk", "read-only", "rejected-recording"],
)
def test_failed_write_rolls_back_the_take_and_preserves_the_settled_result(
    connection: Connection,
    wav: bytes,
    constraint: str,
    restore: str,
    message: str,
) -> None:
    ledger = ledger_for_approval(connection)
    run = ledger.admit(
        GenerationQuote(rendered(), Generation(SONG, 1), RequestPrice(dollars("3"))),
        RunLimits(dollars("5"), 1, 0),
        "solo",
    )
    key = run.run_id, "solo"
    settled = ledger.record_progress(
        *key,
        GenerationReport(Evidence(Status.SETTLED, "job", dollars("1.75")), ("result",)),
    )
    performance = GeneratedPerformance("result", wav)
    take = Take.create(TERMINAL.revision, sha256(wav).hexdigest())
    takes = SqliteTakeStore(lambda: nullcontext(connection), WavPackCodec())

    connection.execute(constraint)
    with pytest.raises(RegistrationFailed, match=message):
        takes.register_generated_take(*key, take, performance)
    assert takes.list_take_ids_for_song_passage(SONG) == ()
    assert ledger.progress(*key) == settled
    assert settled.pending == ("result",)

    connection.execute(restore)
    saved = takes.register_generated_take(*key, take, performance)
    assert takes.list_take_ids_for_song_passage(SONG) == (saved,)
    assert takes.read_audio(take.original_audio.ref) == wav
    assert not ledger.progress(*key).outstanding
    assert ledger.get(run.run_id).balance.spent == dollars("1.75")
    assert ledger.get(run.run_id).attempts[SONG].remaining == 0


def test_another_window_registers_the_same_result_while_the_first_encodes_it(
    connection: Connection, wav: bytes
) -> None:
    ledger = ledger_for_approval(connection)
    run = ledger.admit(
        GenerationQuote(rendered(), Generation(SONG, 1), RequestPrice(USD(0))),
        RunLimits(USD(0), 1, 0),
        "solo",
    )
    ledger.record_progress(
        run.run_id,
        "solo",
        GenerationReport(Evidence(Status.SETTLED, charge=USD(0)), ("a",)),
    )
    audio = GeneratedPerformance("a", wav)
    winner = Take.create(TERMINAL.revision, sha256(wav).hexdigest())
    second = SqliteTakeStore(lambda: nullcontext(connection), WavPackCodec())

    class ConcurrentCodec(WavPackCodec):
        def encode(self, wav: bytes) -> bytes:
            second.register_generated_take(run.run_id, "solo", winner, audio)
            return super().encode(wav)

    first = SqliteTakeStore(lambda: nullcontext(connection), ConcurrentCodec())
    candidate = Take.create(TERMINAL.revision, sha256(wav).hexdigest())
    result = first.register_generated_take(run.run_id, "solo", candidate, audio)
    assert result == winner.original_audio.ref.take_id
    assert second.list_take_ids_for_song_passage(SONG) == (result,)


def test_each_requested_original_is_due_once_even_across_partial_delivery(
    connection: Connection, wav: bytes
) -> None:
    ledger = ledger_for_approval(connection)
    limits = RunLimits(USD(0), 3, 0)
    run = ledger.admit(
        GenerationQuote(rendered(), Generation(SONG, 2), RequestPrice(USD(0))),
        limits,
        "pair",
        automatic_review=True,
    )
    ledger.record_progress(
        run.run_id, "pair", GenerationReport(Evidence(Status.ACCEPTED), ("a", "b"))
    )
    takes = SqliteTakeStore(lambda: nullcontext(connection), WavPackCodec())
    reviews = SqliteTakeReviewStore(lambda: nullcontext(connection))
    assert reviews.pending_originals() == ()

    def register(operation: str, result: str) -> Take:
        take = Take.create(TERMINAL.revision, sha256(wav).hexdigest())
        takes.register_generated_take(
            run.run_id, operation, take, GeneratedPerformance(result, wav)
        )
        return take

    first = register("pair", "a")
    ref = first.original_audio.ref
    assert reviews.pending_originals() == (ref,)
    observation = ListenerObservation(ref, "recorded", EvidenceSource.FULL_MIX, ())
    manual = TakeReview.create(first, TERMINAL, observation)
    reviews.save_if_absent(manual)
    assert reviews.pending_originals() == (ref,)
    automatic = TakeReview.create(first, TERMINAL, observation)
    assert reviews.complete_automatic_review(automatic)
    assert not reviews.complete_automatic_review(
        TakeReview.create(first, TERMINAL, observation)
    )
    assert reviews.find(automatic.review_id) == automatic
    assert len(reviews.list_for_revision(ref)) == 2
    register("pair", "a")
    assert reviews.pending_originals() == ()
    ledger.admit(
        GenerationQuote(rendered(), Generation(SONG, 1), RequestPrice(USD(0))),
        limits,
        "manual",
    )
    ledger.record_progress(
        run.run_id, "manual", GenerationReport(Evidence(Status.ACCEPTED), ("b",))
    )
    register("manual", "b")
    second = register("pair", "b")
    assert reviews.pending_originals() == (second.original_audio.ref,)
