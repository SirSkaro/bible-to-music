from dataclasses import FrozenInstanceError
from hashlib import sha256
from unittest.mock import Mock

import pytest

from bible_music.app.generation.commands import GenerateTakeCommand
from bible_music.app.generation.errors import GenerationFailed, GenerationRejected
from bible_music.app.generation.generation import GenerateTake, GetGenerationOffer
from bible_music.app.generation.queries import GenerationOfferQuery
from bible_music.app.generation.views import (
    AllowanceView,
    GeneratedTakeView,
    GenerationOfferView,
)
from bible_music.domain.arrangement import Arrangement, LyricPlacement
from bible_music.domain.production_run import (
    Evidence,
    Generation,
    ProductionRun,
    Reservation,
    RunLimits,
    Status,
)
from bible_music.domain.recording_storage import (
    RecordingLimit,
    WorkspaceRecordingStorage,
)
from bible_music.domain.scripture import (
    PassagePlanRevision,
    ScriptureRange,
    SongPassage,
)
from tests.fixtures.treatments import VERSE_ONLY

pytestmark = [pytest.mark.unit, pytest.mark.q2]

SONG = SongPassage(PassagePlanRevision("plan", "2"), ScriptureRange("edition", 7, 10))
APPROVAL = Arrangement.create(
    "3",
    SONG,
    ("Begin", "again", "today."),
    (LyricPlacement("Verse", "Lead", SONG.scripture),),
    VERSE_ONLY,
)
COMMAND = GenerateTakeCommand(APPROVAL.revision, SONG, 4, "request")
LIMITS = RunLimits(0, 4, 0)


def test_admit_register_and_settle_one_performance_in_the_same_run() -> None:
    ledger = Mock()
    takes = Mock()
    generator = Mock()
    reservation = Reservation("request", 0, Generation(SONG, 1))
    held = ProductionRun.create(LIMITS).reserve(
        reservation, WorkspaceRecordingStorage(RecordingLimit(None), 0, ())
    )
    ledger.admit.return_value = held, APPROVAL

    def perform(approval: Arrangement) -> bytes:
        ledger.admit.assert_called_once_with(
            APPROVAL.revision, LIMITS, "request", 0, Generation(SONG, 1)
        )
        assert approval == APPROVAL
        return b"the arranged words"

    generator.generate.side_effect = perform
    result = GenerateTake(ledger, generator, takes)(COMMAND)
    ledger.record.assert_called_once_with(
        held.run_id, "request", Evidence(Status.SETTLED, charge_cents=0)
    )
    take, recording = takes.register_take.call_args.args
    assert take.arrangement_revision == APPROVAL.revision
    assert recording == b"the arranged words"
    assert take.original_audio.sha256 == sha256(recording).hexdigest()
    assert result.take_id == take.original_audio.ref.take_id


@pytest.mark.parametrize(
    ("failure", "outcome"),
    [
        (GenerationRejected("Unavailable"), Evidence(Status.REJECTED)),
        (GenerationFailed("No recording"), Evidence(Status.SETTLED, charge_cents=0)),
    ],
)
def test_only_a_confirmed_refusal_releases_the_attempt(
    failure: Exception, outcome: Evidence
) -> None:
    ledger, generator, takes = Mock(), Mock(), Mock()
    run = ProductionRun.create(LIMITS)
    ledger.admit.return_value = run, APPROVAL
    generator.generate.side_effect = failure
    with pytest.raises(type(failure), match=str(failure)):
        GenerateTake(ledger, generator, takes)(COMMAND)
    ledger.record.assert_called_once_with(run.run_id, "request", outcome)
    takes.register_take.assert_not_called()


def test_offer_distinguishes_a_new_plan_from_the_next_song_and_a_used_attempt() -> None:

    reader = Mock()
    offer = GetGenerationOffer(reader)
    query = GenerationOfferQuery(SONG)
    reader.offline_run.return_value = None
    assert offer(query) == GenerationOfferView(1, 0, 0, None)
    reader.offline_run.assert_called_once_with(SONG.plan_revision)
    run = ProductionRun.create(LIMITS).reserve(
        Reservation("one", 0, Generation(SONG, 1)),
        WorkspaceRecordingStorage(RecordingLimit(None), 0, ()),
    )
    reader.offline_run.return_value = run
    assert offer(query) == GenerationOfferView(1, 0, 0, AllowanceView(4, 3))
    other = SongPassage(SONG.plan_revision, ScriptureRange("edition", 10, 13))
    assert offer(GenerationOfferQuery(other)) == GenerationOfferView(
        1, 0, 0, AllowanceView(4, 4)
    )


@pytest.mark.parametrize(
    ("value", "field"),
    [
        (COMMAND, "approval"),
        (GenerationOfferQuery(SONG), "song"),
        (GenerationOfferView(1, 0, 0, None), "performances"),
        (AllowanceView(4, 2), "remaining"),
        (GeneratedTakeView("take"), "take_id"),
    ],
)
def test_generation_contracts_are_immutable(value: object, field: str) -> None:
    with pytest.raises(FrozenInstanceError):
        setattr(value, field, getattr(value, field))


def test_refused_admission_never_reaches_the_generator() -> None:
    ledger, generator, takes = Mock(), Mock(), Mock()
    ledger.admit.side_effect = ValueError("Insufficient attempts")
    with pytest.raises(ValueError, match="Insufficient attempts"):
        GenerateTake(ledger, generator, takes)(COMMAND)
    generator.generate.assert_not_called()
    takes.register_take.assert_not_called()
    ledger.record.assert_not_called()


def test_a_failed_save_still_counts_the_attempt() -> None:
    ledger, generator, takes = Mock(), Mock(), Mock()
    run = ProductionRun.create(LIMITS)
    ledger.admit.return_value = run, APPROVAL
    generator.generate.return_value = b"performance"
    takes.register_take.side_effect = OSError("Disk full")
    with pytest.raises(OSError, match="Disk full"):
        GenerateTake(ledger, generator, takes)(COMMAND)
    ledger.record.assert_called_once_with(
        run.run_id, "request", Evidence(Status.SETTLED, charge_cents=0)
    )
