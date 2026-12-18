from dataclasses import FrozenInstanceError, replace
from hashlib import sha256
from unittest.mock import Mock

import pytest

from bible_music.app.generation.commands import GenerateTakesCommand
from bible_music.app.generation.errors import (
    GenerationFailed,
    GenerationRejected,
    RegistrationFailed,
)
from bible_music.app.generation.generation import GenerateTakes, GetGenerationOffer
from bible_music.app.generation.queries import GenerationOfferQuery
from bible_music.app.generation.views import (
    AllowanceView,
    GeneratedTakesView,
    GenerationOfferView,
)
from bible_music.domain.arrangement import Arrangement, LyricPlacement
from bible_music.domain.creative_direction import Authority, Direction
from bible_music.domain.generation_request import (
    GeneratedPerformance,
    GenerationRequest,
)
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
PROMPT = "  Tango — très doux.\nPiano\u00a0solo.  "
APPROVAL = Arrangement.create(
    "3",
    SONG,
    ("Begin", "again", "today."),
    (LyricPlacement("Verse", "Lead", SONG.scripture),),
    replace(
        VERSE_ONLY,
        brief=replace(VERSE_ONLY.brief, prompt=Direction(Authority.FIXED, PROMPT)),
        prompt=PROMPT,
    ),
)
REQUEST = GenerationRequest(
    APPROVAL.revision, "Studio", "[Verse]\nBegin again today.", PROMPT, "Solo"
)
COMMAND = GenerateTakesCommand(replace(APPROVAL.revision), SONG, 4, "request")
LIMITS = RunLimits(0, 4, 0)


def test_admit_register_and_settle_one_performance_in_the_same_run() -> None:
    ledger = Mock()
    takes = Mock()
    generator = Mock()
    reservation = Reservation("request", 0, Generation(SONG, 1))
    held = ProductionRun.create(LIMITS).reserve(
        reservation, WorkspaceRecordingStorage(RecordingLimit(None), 0, ())
    )
    ledger.admit.return_value = held
    approvals = Mock()
    approvals.latest_arrangement.return_value = APPROVAL
    generator.performance_count.return_value = 1
    generator.prepare.return_value = REQUEST

    def perform(request: GenerationRequest) -> tuple[GeneratedPerformance, ...]:
        ledger.admit.assert_called_once_with(
            REQUEST, LIMITS, "request", 0, Generation(SONG, 1)
        )
        generator.prepare.assert_called_once_with(APPROVAL)
        approvals.latest_arrangement.assert_called_once_with(SONG)
        assert request == REQUEST
        assert request.prompt == "  Tango — très doux.\nPiano\u00a0solo.  "
        return (GeneratedPerformance("solo", b"the arranged words"),)

    generator.generate.side_effect = perform
    takes.register_generated_take.return_value = "registered"
    result = GenerateTakes(approvals, ledger, generator, takes)(COMMAND)
    ledger.record.assert_called_once_with(
        held.run_id, "request", Evidence(Status.SETTLED, charge_cents=0)
    )
    run_id, operation, take, performance = takes.register_generated_take.call_args.args
    assert (run_id, operation) == (held.run_id, "request")
    assert take.arrangement_revision == APPROVAL.revision
    assert performance == GeneratedPerformance("solo", b"the arranged words")
    assert take.original_audio.sha256 == sha256(performance.wav).hexdigest()
    assert result.take_ids == ("registered",)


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
    approvals = Mock()
    approvals.latest_arrangement.return_value = APPROVAL
    generator.performance_count.return_value = 1
    generator.prepare.return_value = REQUEST
    run = ProductionRun.create(LIMITS)
    ledger.admit.return_value = run
    generator.generate.side_effect = failure
    with pytest.raises(type(failure), match=str(failure)):
        GenerateTakes(approvals, ledger, generator, takes)(COMMAND)
    ledger.record.assert_called_once_with(run.run_id, "request", outcome)
    takes.register_generated_take.assert_not_called()


def test_offer_distinguishes_a_new_plan_from_the_next_song_and_a_used_attempt() -> None:

    reader = Mock()
    generator = Mock()
    generator.performance_count.return_value = 1
    offer = GetGenerationOffer(reader, generator)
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
        (GeneratedTakesView(("take",)), "take_ids"),
    ],
)
def test_generation_contracts_are_immutable(value: object, field: str) -> None:
    with pytest.raises(FrozenInstanceError):
        setattr(value, field, getattr(value, field))


def test_refused_admission_never_reaches_the_generator() -> None:
    ledger, generator, takes = Mock(), Mock(), Mock()
    approvals = Mock()
    approvals.latest_arrangement.return_value = APPROVAL
    generator.performance_count.return_value = 1
    generator.prepare.return_value = REQUEST
    ledger.admit.side_effect = ValueError("Insufficient attempts")
    with pytest.raises(ValueError, match="Insufficient attempts"):
        GenerateTakes(approvals, ledger, generator, takes)(COMMAND)
    generator.generate.assert_not_called()
    takes.register_generated_take.assert_not_called()
    ledger.record.assert_not_called()


def test_a_failed_save_still_counts_the_attempt() -> None:
    ledger, generator, takes = Mock(), Mock(), Mock()
    approvals = Mock()
    approvals.latest_arrangement.return_value = APPROVAL
    generator.performance_count.return_value = 1
    generator.prepare.return_value = REQUEST
    run = ProductionRun.create(LIMITS)
    ledger.admit.return_value = run
    generator.generate.return_value = (GeneratedPerformance("solo", b"performance"),)
    takes.register_generated_take.side_effect = OSError("Disk full")
    with pytest.raises(OSError, match="Disk full"):
        GenerateTakes(approvals, ledger, generator, takes)(COMMAND)
    ledger.record.assert_called_once_with(
        run.run_id, "request", Evidence(Status.SETTLED, charge_cents=0)
    )


@pytest.mark.parametrize(
    "latest",
    [None, replace(APPROVAL, revision=replace(APPROVAL.revision, revision="4"))],
)
def test_stale_approval_is_refused_before_preparing_any_input(
    latest: Arrangement | None,
) -> None:
    approvals, ledger, generator = Mock(), Mock(), Mock()
    approvals.latest_arrangement.return_value = latest
    with pytest.raises(ValueError, match="latest approved"):
        GenerateTakes(approvals, ledger, generator, Mock())(COMMAND)
    generator.prepare.assert_not_called()
    ledger.admit.assert_not_called()


def test_a_generator_cannot_rewrite_the_approved_prompt_before_admission() -> None:
    approvals, ledger, generator = Mock(), Mock(), Mock()
    approvals.latest_arrangement.return_value = APPROVAL
    generator.prepare.return_value = replace(REQUEST, prompt=PROMPT.strip())
    with pytest.raises(ValueError, match="verbatim"):
        GenerateTakes(approvals, ledger, generator, Mock())(COMMAND)
    ledger.admit.assert_not_called()
    generator.generate.assert_not_called()


def test_unsupported_direction_never_spends_an_attempt() -> None:
    approvals, ledger, generator = Mock(), Mock(), Mock()
    approvals.latest_arrangement.return_value = APPROVAL
    generator.prepare.side_effect = GenerationRejected(
        "Prompt exceeds the generator limit."
    )
    with pytest.raises(GenerationRejected, match="limit"):
        GenerateTakes(approvals, ledger, generator, Mock())(COMMAND)
    ledger.admit.assert_not_called()
    generator.generate.assert_not_called()


@pytest.mark.parametrize(
    ("results", "saved"),
    [
        ((), ()),
        (("a",), ("first",)),
        (("a", "a", "b"), ("first", "second")),
    ],
)
def test_accepted_pair_costs_two_attempts_regardless_of_usable_recordings(
    results: tuple[str, ...], saved: tuple[str, ...]
) -> None:
    approvals, ledger, generator, takes = Mock(), Mock(), Mock(), Mock()
    approvals.latest_arrangement.return_value = APPROVAL
    generator.prepare.return_value = REQUEST
    generator.performance_count.return_value = 2
    generator.generate.return_value = tuple(
        GeneratedPerformance(result_id, b"same audio") for result_id in results
    )
    run = ProductionRun.create(LIMITS)
    ledger.admit.return_value = run
    takes.register_generated_take.side_effect = saved
    result = GenerateTakes(approvals, ledger, generator, takes)(COMMAND)
    assert result.take_ids == saved
    ledger.admit.assert_called_once_with(
        REQUEST, LIMITS, "request", 0, Generation(SONG, 2)
    )
    generator.generate.assert_called_once_with(REQUEST)
    ledger.record.assert_called_once_with(
        run.run_id, "request", Evidence(Status.SETTLED, charge_cents=0)
    )
    assert takes.register_generated_take.call_count == len(saved)


def test_a_bad_recording_does_not_hide_a_good_one() -> None:
    approvals, ledger, generator, takes = Mock(), Mock(), Mock(), Mock()
    approvals.latest_arrangement.return_value = APPROVAL
    generator.prepare.return_value = REQUEST
    generator.performance_count.return_value = 2
    generator.generate.return_value = (
        GeneratedPerformance("a", b"broken"),
        GeneratedPerformance("b", b"valid"),
    )
    takes.register_generated_take.side_effect = [
        RegistrationFailed("Unreadable WAV"),
        "second",
    ]
    result = GenerateTakes(approvals, ledger, generator, takes)(COMMAND)
    assert result.take_ids == ("second",)
    assert result.failures == ("Unreadable WAV",)
