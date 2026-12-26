from dataclasses import FrozenInstanceError, replace
from hashlib import sha256
from unittest.mock import Mock, create_autospec

import pytest

from bible_music.app.generation.commands import GenerateTakesCommand
from bible_music.app.generation.errors import (
    GenerationFailed,
    GenerationRejected,
    RegistrationFailed,
)
from bible_music.app.generation.generation import (
    GenerateTakes,
    GeneratorSelection,
    GetGenerationOffer,
)
from bible_music.app.generation.mapping.generation import request_preview
from bible_music.app.generation.ports.outbound import GenerationLedger, PlanRunReader
from bible_music.app.generation.queries import GenerationOfferQuery
from bible_music.app.generation.views import (
    AllowanceView,
    GenerationOfferView,
    RequestPreviewView,
)
from bible_music.domain.arrangement import Arrangement, LyricPlacement
from bible_music.domain.creative_direction import Authority, Direction
from bible_music.domain.generation_progress import (
    GenerationProgress,
    GenerationReport,
    Recording,
)
from bible_music.domain.generation_request import (
    GeneratedPerformance,
    GenerationRequest,
    GeneratorIdentity,
)
from bible_music.domain.production_run import (
    Evidence,
    Generation,
    GenerationQuote,
    PriceBasis,
    ProductionRun,
    RequestPrice,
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
from bible_music.domain.usd import USD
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
    APPROVAL.revision,
    GeneratorIdentity("local", "Studio"),
    "[Verse]\nBegin again today.",
    PROMPT,
    "Solo",
)
COMMAND = GenerateTakesCommand(replace(APPROVAL.revision), SONG, 4, "request")
LIMITS = RunLimits(USD(0), 4, 0)


FREE = Evidence(Status.SETTLED, charge=USD(0))


def selected(generator: Mock) -> GeneratorSelection:
    generator.identity.return_value = REQUEST.generator
    preference = Mock()
    preference.current.return_value = replace(REQUEST.generator)
    return GeneratorSelection(preference, (generator,))


def offered(ledger: Mock, generator: Mock, *results: str) -> GenerationProgress:
    held = ProductionRun.create(LIMITS).reserve(
        Reservation(
            "request",
            RequestPrice(USD(0)),
            Generation(SONG, generator.performance_count.return_value),
        ),
        WorkspaceRecordingStorage(RecordingLimit(None), 0, ()),
    )
    ledger.admit.return_value = held
    report = GenerationReport(FREE, results)
    progress = GenerationProgress(
        held.run_id, REQUEST, held.operation("request")
    ).advance(report)
    ledger.record_progress.return_value = progress
    generator.submit.return_value = report, ()
    return progress


def test_admit_register_and_settle_one_performance_in_the_same_run() -> None:
    ledger = Mock()
    takes = Mock()
    generator = Mock()
    reservation = Reservation("request", RequestPrice(USD(0)), Generation(SONG, 1))
    held = ProductionRun.create(LIMITS).reserve(
        reservation, WorkspaceRecordingStorage(RecordingLimit(None), 0, ())
    )
    ledger.admit.return_value = held
    approvals = Mock()
    approvals.latest_arrangement.return_value = APPROVAL
    generator.performance_count.return_value = 1
    generator.prepare.return_value = REQUEST

    report = GenerationReport(FREE, ("solo",))
    progress = GenerationProgress(
        held.run_id, REQUEST, held.operation("request")
    ).advance(report)
    ledger.record_progress.return_value = progress
    ledger.progress.return_value = replace(
        progress, recordings=(Recording("solo", "registered"),)
    )

    def perform(
        run_id: str, operation_id: str, request: GenerationRequest
    ) -> tuple[GenerationReport, tuple[GeneratedPerformance, ...]]:
        assert (run_id, operation_id) == (held.run_id, "request")
        ledger.admit.assert_called_once_with(
            GenerationQuote(REQUEST, Generation(SONG, 1), RequestPrice(USD(0))),
            LIMITS,
            operation_id="request",
            run_id=None,
        )
        generator.prepare.assert_called_once_with(APPROVAL)
        approvals.latest_arrangement.assert_called_once_with(SONG)
        assert request == REQUEST
        assert request.prompt == "  Tango — très doux.\nPiano\u00a0solo.  "
        return report, (GeneratedPerformance("solo", b"the arranged words"),)

    generator.submit.side_effect = perform
    takes.register_generated_take.return_value = "registered"
    result = GenerateTakes(approvals, ledger, selected(generator), takes)(COMMAND)
    ledger.record_progress.assert_called_once_with(held.run_id, "request", report)
    run_id, operation, take, performance = takes.register_generated_take.call_args.args
    assert (run_id, operation) == (held.run_id, "request")
    assert take.arrangement_revision == APPROVAL.revision
    assert performance == GeneratedPerformance("solo", b"the arranged words")
    assert take.original_audio.sha256 == sha256(performance.wav).hexdigest()
    assert result.take_ids == ("registered",)


@pytest.mark.parametrize(
    ("failure", "outcome"),
    [
        (
            GenerationRejected("Unavailable"),
            GenerationReport(Evidence(Status.REJECTED)),
        ),
        (GenerationFailed("No recording", FREE), GenerationReport(FREE, ())),
    ],
)
def test_only_a_confirmed_refusal_releases_the_attempt(
    failure: Exception, outcome: GenerationReport
) -> None:
    ledger, generator, takes = Mock(), Mock(), Mock()
    approvals = Mock()
    approvals.latest_arrangement.return_value = APPROVAL
    generator.performance_count.return_value = 1
    generator.prepare.return_value = REQUEST
    run = ProductionRun.create(LIMITS)
    ledger.admit.return_value = run
    generator.submit.side_effect = failure
    with pytest.raises(type(failure), match=str(failure)):
        GenerateTakes(approvals, ledger, selected(generator), takes)(COMMAND)
    ledger.record_progress.assert_called_once_with(run.run_id, "request", outcome)
    takes.register_generated_take.assert_not_called()


def test_offer_distinguishes_a_new_plan_from_the_next_song_and_a_used_attempt() -> None:

    reader = Mock()
    generator = Mock()
    generator.performance_count.return_value = 1
    offer = GetGenerationOffer(reader, selected(generator), Mock())
    query = GenerationOfferQuery(SONG, APPROVAL.revision)
    reader.generations.return_value = ()
    reader.run_for_plan.return_value = None
    assert offer(query) == GenerationOfferView(1, 0, None)
    reader.run_for_plan.assert_called_once_with(plan=SONG.plan_revision, run_id=None)
    run = ProductionRun.create(LIMITS).reserve(
        Reservation("one", RequestPrice(USD(0)), Generation(SONG, 1)),
        WorkspaceRecordingStorage(RecordingLimit(None), 0, ()),
    )
    reader.run_for_plan.return_value = run
    assert offer(query) == GenerationOfferView(1, 0, AllowanceView(4, 3, 0, 0, 0, 0))
    other = SongPassage(SONG.plan_revision, ScriptureRange("edition", 10, 13))
    assert offer(GenerationOfferQuery(other, APPROVAL.revision)) == GenerationOfferView(
        1, 0, AllowanceView(4, 4, 0, 0, 0, 0)
    )


@pytest.mark.parametrize(
    ("value", "field"),
    [
        (COMMAND, "approval"),
        (GenerationOfferQuery(SONG, APPROVAL.revision), "song"),
        (GenerationOfferView(1, 0, None), "performances"),
        (AllowanceView(4, 2, 0, 0, 0, 0), "remaining"),
        (request_preview(REQUEST, 1), "lyrics"),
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
        GenerateTakes(approvals, ledger, selected(generator), takes)(COMMAND)
    generator.submit.assert_not_called()
    takes.register_generated_take.assert_not_called()
    ledger.record_progress.assert_not_called()


def test_a_failed_save_still_counts_the_attempt() -> None:
    ledger, generator, takes = Mock(), Mock(), Mock()
    approvals = Mock()
    approvals.latest_arrangement.return_value = APPROVAL
    generator.performance_count.return_value = 1
    generator.prepare.return_value = REQUEST
    progress = offered(ledger, generator, "solo")
    generator.retrieve.return_value = b"performance"
    takes.register_generated_take.side_effect = OSError("Disk full")
    with pytest.raises(OSError, match="Disk full"):
        GenerateTakes(approvals, ledger, selected(generator), takes)(COMMAND)
    ledger.record_progress.assert_called_once_with(
        progress.run_id, "request", GenerationReport(FREE, ("solo",))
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
        GenerateTakes(approvals, ledger, selected(generator), Mock())(COMMAND)
    generator.prepare.assert_not_called()
    ledger.admit.assert_not_called()


def test_a_generator_cannot_rewrite_the_approved_prompt_before_admission() -> None:
    approvals, ledger, generator = Mock(), Mock(), Mock()
    approvals.latest_arrangement.return_value = APPROVAL
    generator.prepare.return_value = replace(REQUEST, prompt=PROMPT.strip())
    with pytest.raises(ValueError, match="verbatim"):
        GenerateTakes(approvals, ledger, selected(generator), Mock())(COMMAND)
    ledger.admit.assert_not_called()
    generator.submit.assert_not_called()


def test_unsupported_direction_never_spends_an_attempt() -> None:
    approvals, ledger, generator = Mock(), Mock(), Mock()
    approvals.latest_arrangement.return_value = APPROVAL
    generator.prepare.side_effect = GenerationRejected(
        "Prompt exceeds the generator limit."
    )
    with pytest.raises(GenerationRejected, match="limit"):
        GenerateTakes(approvals, ledger, selected(generator), Mock())(COMMAND)
    ledger.admit.assert_not_called()
    generator.submit.assert_not_called()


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
    progress = offered(ledger, generator, *results)
    ledger.progress.return_value = replace(
        progress,
        recordings=tuple(
            Recording(result, take)
            for result, take in zip(dict.fromkeys(results), saved, strict=True)
        ),
    )
    generator.retrieve.return_value = b"same audio"
    takes.register_generated_take.side_effect = saved
    result = GenerateTakes(approvals, ledger, selected(generator), takes)(COMMAND)
    assert result.take_ids == saved
    ledger.admit.assert_called_once_with(
        GenerationQuote(REQUEST, Generation(SONG, 2), RequestPrice(USD(0))),
        LIMITS,
        operation_id="request",
        run_id=None,
    )
    generator.submit.assert_called_once_with(progress.run_id, "request", REQUEST)
    ledger.record_progress.assert_called_once_with(
        progress.run_id, "request", GenerationReport(FREE, results)
    )
    assert takes.register_generated_take.call_count == len(saved)


def test_a_bad_recording_does_not_hide_a_good_one() -> None:
    approvals, ledger, generator, takes = Mock(), Mock(), Mock(), Mock()
    approvals.latest_arrangement.return_value = APPROVAL
    generator.prepare.return_value = REQUEST
    generator.performance_count.return_value = 2
    progress = offered(ledger, generator, "a", "b")
    ledger.progress.return_value = replace(
        progress, recordings=(Recording("a"), Recording("b", "second"))
    )
    generator.retrieve.side_effect = [b"broken", b"valid"]
    takes.register_generated_take.side_effect = [
        RegistrationFailed("Unreadable WAV"),
        "second",
    ]
    result = GenerateTakes(approvals, ledger, selected(generator), takes)(COMMAND)
    assert result.take_ids == ("second",)
    assert result.failures == ("Unreadable WAV",)


def test_an_unconfirmed_submission_remains_held_and_visible_on_reopening() -> None:
    ledger, generator, takes, approvals = Mock(), Mock(), Mock(), Mock()
    approvals.latest_arrangement.return_value = APPROVAL
    generator.prepare.return_value = REQUEST
    generator.performance_count.return_value = 2
    offered(ledger, generator)
    run = ledger.admit.return_value
    report = GenerationReport(Evidence(Status.UNCERTAIN))
    generator.submit.return_value = report, ()
    uncertain = GenerationProgress(
        run.run_id, REQUEST, run.operation("request")
    ).advance(report)
    ledger.record_progress.return_value = uncertain
    result = GenerateTakes(approvals, ledger, selected(generator), takes)(COMMAND)
    ledger.record_progress.assert_called_once_with(run.run_id, "request", report)
    assert result.status == "UNCERTAIN" and result.outstanding
    ledger.run_for_plan.return_value = run
    ledger.generations.return_value = (uncertain,)
    offer = GetGenerationOffer(ledger, selected(generator), approvals)(
        GenerationOfferQuery(SONG, APPROVAL.revision)
    )
    ledger.generations.assert_called_once_with(SONG)
    assert offer.operations == (result,)
    assert offer.allowance == AllowanceView(4, 2, 0, 0, 0, 0)
    generator.submit.assert_called_once()
    generator.retrieve.assert_not_called()
    takes.register_generated_take.assert_not_called()


def test_a_preference_change_after_the_offer_cannot_silently_generate_speech() -> None:
    approvals, ledger, generator, preferences = Mock(), Mock(), Mock(), Mock()
    approvals.latest_arrangement.return_value = APPROVAL
    generator.performance_count.return_value = 1
    generator.identity.return_value = REQUEST.generator
    preferences.current.return_value = REQUEST.generator
    selection = GeneratorSelection(preferences, (generator,))
    offer = GetGenerationOffer(ledger, selection, approvals)
    ledger.run_for_plan.return_value = None
    ledger.generations.return_value = ()
    assert offer(GenerationOfferQuery(SONG, APPROVAL.revision)).performances == 1
    other = GeneratorIdentity("mureka", "song", "mureka-o2")
    preferences.current.return_value = other
    preferences.label.return_value = "Mureka · O2"
    blocked = offer(GenerationOfferQuery(SONG, APPROVAL.revision))
    assert blocked.performances == 0
    assert "Mureka · O2" in blocked.unavailable
    preferences.label.assert_called_once_with(other)
    with pytest.raises(GenerationRejected, match="unavailable"):
        GenerateTakes(approvals, ledger, selection, Mock())(COMMAND)
    ledger.admit.assert_not_called()
    generator.prepare.assert_not_called()
    generator.submit.assert_not_called()


def test_an_adapter_cannot_prepare_work_for_another_generator() -> None:
    approvals, ledger, generator = Mock(), Mock(), Mock()
    approvals.latest_arrangement.return_value = APPROVAL
    generator.prepare.return_value = replace(
        REQUEST, generator=replace(REQUEST.generator, provider="other")
    )
    with pytest.raises(ValueError, match="original generator"):
        GenerateTakes(approvals, ledger, selected(generator), Mock())(COMMAND)
    ledger.admit.assert_not_called()


def test_a_preview_preserves_the_absence_of_a_model_and_prompt() -> None:
    local = replace(REQUEST, prompt=None)
    view = request_preview(local, 1)
    assert view.model is None
    assert view.prompt is None
    assert view.engine == "Studio"


def test_inspection_does_not_offer_free_submission_or_reserve_the_preview_count() -> (
    None
):
    ledger, approvals, preference, preparation = Mock(), Mock(), Mock(), Mock()
    ledger.run_for_plan.return_value = None
    ledger.generations.return_value = ()
    approvals.latest_arrangement.return_value = APPROVAL
    identity = GeneratorIdentity("studio", "song", "quartet")
    preference.current.return_value = identity
    preference.label.return_value = "Quartet"
    preparation.identity.return_value = identity
    preparation.prepare.return_value = replace(REQUEST, generator=identity)
    preparation.performance_count.return_value = 2
    selection = GeneratorSelection(preference, (), (preparation,))
    inspect = GetGenerationOffer(ledger, selection, approvals)
    query = GenerationOfferQuery(SONG, APPROVAL.revision)
    offer = inspect(query)
    preference.current.assert_called_once_with()
    approvals.latest_arrangement.assert_called_once_with(SONG)
    preparation.prepare.assert_called_once_with(APPROVAL)
    assert offer.preview == RequestPreviewView(
        APPROVAL.revision.arrangement_id,
        "3",
        "studio",
        "song",
        "quartet",
        2,
        "Solo",
        PROMPT,
        "[Verse]\nBegin again today.",
    )
    assert offer.price_billionths is None
    assert offer.performances == 0 and "Quartet" in offer.unavailable
    assert offer.allowance is None
    with pytest.raises(GenerationRejected, match="Quartet"):
        GenerateTakes(approvals, ledger, selection, Mock())(COMMAND)
    ledger.admit.assert_not_called()
    preparation.submit.assert_not_called()


def test_a_stale_or_incompatible_preview_preserves_the_outstanding_request() -> None:
    ledger, approvals, preference, preparation = Mock(), Mock(), Mock(), Mock()
    preference.current.return_value = preparation.identity.return_value = (
        REQUEST.generator
    )
    run = ProductionRun.create(LIMITS).reserve(
        Reservation("earlier", RequestPrice(USD(0)), Generation(SONG, 3)),
        WorkspaceRecordingStorage(RecordingLimit(None), 0, ()),
    )
    ledger.run_for_plan.return_value = run
    ledger.generations.return_value = (
        GenerationProgress(run.run_id, REQUEST, run.operation("earlier")),
    )
    inspect = GetGenerationOffer(
        ledger, GeneratorSelection(preference, (), (preparation,)), approvals
    )
    approvals.latest_arrangement.return_value = APPROVAL
    stale = replace(APPROVAL.revision, arrangement_id="earlier")
    blocked = inspect(GenerationOfferQuery(SONG, stale))
    assert "latest approved" in blocked.unavailable
    preparation.prepare.assert_not_called()
    preparation.prepare.side_effect = GenerationRejected(
        "Cannot sing simultaneous lines."
    )
    conflict = inspect(GenerationOfferQuery(SONG, APPROVAL.revision))
    assert conflict.unavailable == "Cannot sing simultaneous lines."
    for offer in (blocked, conflict):
        assert offer.preview is None and offer.performances == 0
        assert offer.allowance == AllowanceView(4, 1, 0, 0, 0, 0)
        (operation,) = offer.operations
        assert operation.operation_id == "earlier" and operation.outstanding
    ledger.admit.assert_not_called()


class PricedPair:
    def __init__(self) -> None:
        self.ledger = create_autospec(GenerationLedger, instance=True, spec_set=True)
        self.reader = create_autospec(PlanRunReader, instance=True, spec_set=True)
        self.reader.run_for_plan.return_value = None
        self.reader.generations.return_value = ()
        self.approvals = Mock()
        self.approvals.latest_arrangement.return_value = APPROVAL
        self.preference = Mock()
        self.preference.current.return_value = REQUEST.generator
        self.preference.label.return_value = "Studio"
        self.preparation = Mock()
        self.preparation.identity.return_value = REQUEST.generator
        self.preparation.prepare.return_value = REQUEST
        self.preparation.performance_count.return_value = 2
        self.provider = Mock()
        self.provider.identity.return_value = REQUEST.generator
        self.provider.preview_price.return_value = RequestPrice(USD(90))
        self.provider.check_price.return_value = RequestPrice(USD(90))
        selection = GeneratorSelection(
            self.preference, (), (self.preparation,), (self.provider,)
        )
        self.offer = GetGenerationOffer(self.reader, selection, self.approvals)
        self.generate = GenerateTakes(self.approvals, self.ledger, selection, Mock())

    def inspect(self) -> GenerationOfferView:
        return self.offer(GenerationOfferQuery(SONG, APPROVAL.revision))


def test_inspect_a_bounded_pair_alongside_an_earlier_hold_and_exact_spend() -> None:
    pair = PricedPair()
    space = WorkspaceRecordingStorage(RecordingLimit(None), 0, ())
    run = ProductionRun.create(RunLimits(USD(180), 4, 0))
    run = run.reserve(
        Reservation("first", RequestPrice(USD(90)), Generation(SONG, 2)), space
    )
    run = run.record("first", Evidence(Status.SETTLED, charge=USD(45)))
    run = run.reserve(
        Reservation("second", RequestPrice(USD(25)), Generation(SONG, 1)), space
    )
    pair.reader.run_for_plan.return_value = run
    offer = pair.inspect()
    assert offer.preview == request_preview(REQUEST, 2)
    assert offer.price_billionths == 90
    assert offer.allowance == AllowanceView(4, 1, 180, 45, 25, 110)
    assert not offer.confirmation and offer.performances == 0
    assert "attempt" in offer.unavailable
    pair.provider.preview_price.assert_called_once_with(REQUEST, 2)
    pair.provider.check_price.assert_not_called()
    pair.ledger.admit.assert_not_called()
    pair.provider.submit_quoted.assert_not_called()


def test_inspection_of_a_started_run_cannot_authorize_another_budget() -> None:
    pair = PricedPair()
    run = ProductionRun.create(RunLimits(USD(140), 4, 1))
    pair.reader.run_for_plan.return_value = run
    offer = pair.offer(GenerationOfferQuery(SONG, APPROVAL.revision, run_id=run.run_id))
    pair.reader.run_for_plan.assert_called_once_with(
        plan=SONG.plan_revision, run_id=run.run_id
    )
    assert offer.confirmation and offer.allowance == AllowanceView(4, 4, 140, 0, 0, 140)
    with pytest.raises(GenerationRejected, match="Inspect"):
        pair.generate(
            replace(COMMAND, budget=USD(140), confirmation=offer.confirmation)
        )
    pair.provider.check_price.assert_not_called()
    pair.ledger.admit.assert_not_called()


@pytest.mark.parametrize(
    "started", [False, True], ids=["first generation", "after planning"]
)
def test_only_the_inspected_terms_reach_submission_after_admission(
    started: bool,
) -> None:
    pair = PricedPair()
    quote = GenerationQuote(REQUEST, Generation(SONG, 2), RequestPrice(USD(90)))
    limits = RunLimits(USD(140), 4, 0)
    original = ProductionRun.create(limits)
    run_id = original.run_id if started else None
    pair.reader.run_for_plan.return_value = original if started else None
    offer = pair.offer(GenerationOfferQuery(SONG, APPROVAL.revision, run_id=run_id))
    assert offer.confirmation and offer.performances == 2
    run = original.reserve(
        Reservation("request", RequestPrice(USD(90)), quote.work),
        WorkspaceRecordingStorage(RecordingLimit(None), 0, ()),
    )
    pair.ledger.admit.return_value = run
    report = GenerationReport(Evidence(Status.UNCERTAIN))
    pair.provider.submit_quoted.return_value = report, ()
    pair.ledger.record_progress.return_value = GenerationProgress(
        run.run_id, REQUEST, run.operation("request")
    ).advance(report)
    result = pair.generate(
        replace(
            COMMAND, budget=USD(140), confirmation=offer.confirmation, run_id=run_id
        )
    )
    assert result.outstanding and result.held_billionths == 90
    pair.ledger.admit.assert_called_once_with(
        quote, limits, operation_id="request", run_id=run_id
    )
    pair.provider.submit_quoted.assert_called_once_with(run.run_id, "request", quote)
    pair.ledger.record_progress.assert_called_once_with(run.run_id, "request", report)


@pytest.mark.parametrize(
    "change",
    [
        "lyrics",
        "vocal",
        "settings",
        "count",
        "price",
        "missing",
        "preference",
        "provider",
        "approval",
    ],
)
def test_changed_terms_require_inspection_before_any_reservation(change: str) -> None:
    pair = PricedPair()
    offer = pair.inspect()
    assert offer.confirmation
    match change:
        case "lyrics":
            pair.preparation.prepare.return_value = replace(REQUEST, lyrics="Changed")
        case "vocal":
            pair.preparation.prepare.return_value = replace(REQUEST, lead_vocal="alto")
        case "settings":
            pair.preparation.prepare.return_value = replace(REQUEST, settings="Choir")
        case "count":
            pair.preparation.performance_count.return_value = 1
        case "price":
            pair.provider.check_price.return_value = RequestPrice(USD(89))
        case "missing":
            pair.provider.check_price.return_value = None
        case "preference":
            pair.preference.current.return_value = GeneratorIdentity("other", "speech")
        case "provider":
            pair.provider.identity.return_value = GeneratorIdentity("other", "song")
        case "approval":
            pair.approvals.latest_arrangement.return_value = replace(
                APPROVAL, revision=replace(APPROVAL.revision, revision="4")
            )
    with pytest.raises(
        (GenerationRejected, ValueError), match=r"Inspect|Price|price|generator|latest"
    ):
        pair.generate(
            replace(COMMAND, budget=USD(140), confirmation=offer.confirmation)
        )
    pair.ledger.admit.assert_not_called()
    pair.provider.submit_quoted.assert_not_called()


def test_a_paid_route_cannot_be_registered_as_free_even_with_an_unknown_price() -> None:
    pair = PricedPair()
    pair.provider.preview_price.return_value = None
    missing = pair.inspect()
    assert missing.preview and not missing.confirmation and not missing.performances
    assert missing.price_billionths is None and "price" in missing.unavailable
    with pytest.raises(GenerationRejected, match="unavailable"):
        pair.generate(COMMAND)
    pair.ledger.admit.assert_not_called()
    with pytest.raises(ValueError, match="free"):
        GeneratorSelection(pair.preference, (pair.provider,), (pair.preparation,))
    with pytest.raises(ValueError, match="free"):
        GeneratorSelection(pair.preference, (pair.provider,), (), (pair.provider,))
    with pytest.raises(ValueError, match="free"):
        GeneratorSelection(
            pair.preference, (pair.provider,), (pair.preparation,), (pair.provider,)
        )


def test_even_a_zero_quote_requires_confirmation_and_all_its_slots() -> None:
    pair = PricedPair()
    pair.provider.preview_price.return_value = RequestPrice(USD(0))
    pair.provider.check_price.return_value = RequestPrice(USD(0))
    offer = pair.inspect()
    assert offer.price_billionths == 0 and offer.confirmation
    pair.ledger.admit.side_effect = ValueError("Insufficient attempts")
    with pytest.raises(ValueError, match="attempts"):
        pair.generate(replace(COMMAND, confirmation=offer.confirmation))
    pair.ledger.admit.assert_called_once_with(
        GenerationQuote(REQUEST, Generation(SONG, 2), RequestPrice(USD(0))),
        LIMITS,
        operation_id="request",
        run_id=None,
    )
    pair.provider.submit_quoted.assert_not_called()


def test_reinspect_a_revised_price_for_only_the_exact_same_request() -> None:
    pair = PricedPair()
    initial = pair.inspect()
    assert initial.price_billionths == 90 and initial.price_basis == "maximum"
    pair.provider.check_price.return_value = RequestPrice(USD(90), PriceBasis.ESTIMATE)
    stale = replace(COMMAND, budget=USD(140), confirmation=initial.confirmation)
    with pytest.raises(GenerationRejected, match="Price changed"):
        pair.generate(stale)
    pair.ledger.admit.assert_not_called()
    pair.provider.submit_quoted.assert_not_called()
    pair.preparation.prepare.return_value = replace(REQUEST)
    updated = pair.inspect()
    assert updated.price_billionths == 90 and updated.price_basis == "estimate"
    assert updated.confirmation and updated.confirmation != initial.confirmation
    pair.preparation.prepare.return_value = replace(REQUEST, lyrics="Different words")
    with pytest.raises(GenerationRejected, match="Inspect"):
        pair.generate(replace(stale, confirmation=updated.confirmation))
    assert pair.inspect().price_basis == "maximum"
    pair.provider.check_price.assert_called_once_with(REQUEST, 2)
    pair.ledger.admit.assert_not_called()


def test_a_changed_estimate_survives_reinspection_but_never_covers_another_count() -> (
    None
):
    pair = PricedPair()
    pair.provider.preview_price.return_value = RequestPrice(
        USD(48_000_000), PriceBasis.ESTIMATE
    )
    pair.provider.check_price.return_value = RequestPrice(
        USD(48_000_001), PriceBasis.ESTIMATE
    )
    first = pair.inspect()
    with pytest.raises(GenerationRejected, match="Price changed"):
        pair.generate(
            replace(COMMAND, confirmation=first.confirmation, budget=USD(1_000_000_000))
        )
    revised = pair.inspect()
    assert (revised.price_billionths, revised.price_basis) == (48_000_001, "estimate")
    assert first.confirmation != revised.confirmation
    pair.preparation.performance_count.return_value = 1
    assert pair.inspect().price_billionths == 48_000_000
    pair.provider.check_price.assert_called_once_with(REQUEST, 2)
    pair.ledger.admit.assert_not_called()
    pair.provider.submit_quoted.assert_not_called()
