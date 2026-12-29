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
    FreeGenerator,
    GenerateTakes,
    GeneratorSelection,
    GetGenerationOffer,
    InspectGeneration,
    PreviewedGenerator,
)
from bible_music.app.generation.mapping.generation import request_preview
from bible_music.app.generation.ports.outbound import (
    GenerationLedger,
    GenerationSnapshotReader,
    PlanRunReader,
)
from bible_music.app.generation.queries import (
    GenerationOfferQuery,
    InspectGenerationQuery,
)
from bible_music.app.generation.views import (
    AllowanceView,
    GenerationHistoryView,
    GenerationInspectionView,
    GenerationOfferView,
    OfferKind,
    RequestPreviewView,
)
from bible_music.app.settings.errors import PreferenceError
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


LEDGER_LIMIT = USD(1_000_000_000)
FREE = Evidence(Status.SETTLED, charge=USD(0))


def selected(generator: Mock) -> GeneratorSelection:
    generator.identity.return_value = REQUEST.generator
    preference = Mock()
    preference.current.return_value = replace(REQUEST.generator)
    return GeneratorSelection(
        preference, (FreeGenerator(generator),), max_ledger_amount=LEDGER_LIMIT
    )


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
            automatic_review=True,
        )
        generator.prepare.assert_called_once_with(APPROVAL)
        approvals.latest_arrangement.assert_called_once_with(SONG)
        assert request == REQUEST
        assert request.prompt == "  Tango — très doux.\nPiano\u00a0solo.  "
        return report, (GeneratedPerformance("solo", b"the arranged words"),)

    generator.submit.side_effect = perform
    takes.register_generated_take.return_value = "registered"
    result = GenerateTakes(approvals, ledger, selected(generator), takes)(
        replace(COMMAND, automatic_review=True)
    )
    ledger.record_progress.assert_called_once_with(held.run_id, "request", report)
    run_id, operation, take, performance = takes.register_generated_take.call_args.args
    assert (run_id, operation) == (held.run_id, "request")
    assert take.arrangement_revision == APPROVAL.revision
    assert performance == GeneratedPerformance("solo", b"the arranged words")
    assert take.original_audio.sha256 == sha256(performance.wav).hexdigest()
    assert result.take_ids == ("registered",)


@pytest.fixture
def free_solo() -> tuple[GenerateTakes, Mock, Mock, Mock]:
    ledger, generator, takes = Mock(), Mock(), Mock()
    approvals = Mock()
    approvals.latest_arrangement.return_value = APPROVAL
    generator.performance_count.return_value = 1
    generator.prepare.return_value = REQUEST
    ledger.admit.return_value = ProductionRun.create(LIMITS)
    return (
        GenerateTakes(approvals, ledger, selected(generator), takes),
        ledger,
        generator,
        takes,
    )


def test_an_unavailable_voice_releases_only_an_unstarted_attempt(
    free_solo: tuple[GenerateTakes, Mock, Mock, Mock],
) -> None:
    generate, ledger, generator, takes = free_solo
    generator.submit.side_effect = GenerationRejected("Unavailable")
    with pytest.raises(GenerationRejected, match="Unavailable"):
        generate(COMMAND)
    quote = GenerationQuote(REQUEST, Generation(SONG, 1), RequestPrice(USD(0)))
    ledger.reject_unsubmitted.assert_called_once_with(
        ledger.admit.return_value.run_id, "request", quote
    )
    takes.register_generated_take.assert_not_called()


def test_a_failed_performance_counts_even_without_a_recording(
    free_solo: tuple[GenerateTakes, Mock, Mock, Mock],
) -> None:
    generate, ledger, generator, takes = free_solo
    generator.submit.side_effect = GenerationFailed("No recording", FREE)
    with pytest.raises(GenerationFailed, match="No recording"):
        generate(COMMAND)
    ledger.record_progress.assert_called_once_with(
        ledger.admit.return_value.run_id, "request", GenerationReport(FREE, ())
    )
    takes.register_generated_take.assert_not_called()


def test_even_free_generation_needs_room_for_every_proposed_performance() -> None:
    reader, approvals, generator = Mock(), Mock(), Mock()
    generator.prepare.return_value = REQUEST
    generator.performance_count.return_value = 2
    approvals.latest_arrangement.return_value = APPROVAL
    reader.run_for_plan.return_value = ProductionRun.create(
        replace(LIMITS, attempts_per_song=1)
    )
    inspect = GetGenerationOffer(reader, selected(generator), approvals)

    offer = inspect(GenerationOfferQuery(SONG, APPROVAL.revision))

    assert offer.performances == 2 and offer.price_billionths == 0
    assert not offer.eligible
    assert "Insufficient attempts" in offer.refusal
    generator.submit.assert_not_called()


def test_offer_distinguishes_a_new_plan_from_the_next_song_and_a_used_attempt() -> None:

    reader = Mock()
    generator = Mock()
    generator.performance_count.return_value = 1
    generator.prepare.return_value = REQUEST
    approvals = Mock()
    approvals.latest_arrangement.return_value = APPROVAL
    offer = GetGenerationOffer(reader, selected(generator), approvals)
    query = GenerationOfferQuery(SONG, APPROVAL.revision)
    reader.run_for_plan.return_value = None
    assert offer(query) == GenerationOfferView(OfferKind.FREE, 1, 0, None)
    reader.run_for_plan.assert_called_once_with(plan=SONG.plan_revision, run_id=None)
    run = ProductionRun.create(LIMITS).reserve(
        Reservation("one", RequestPrice(USD(0)), Generation(SONG, 1)),
        WorkspaceRecordingStorage(RecordingLimit(None), 0, ()),
    )
    reader.run_for_plan.return_value = run
    assert offer(query) == GenerationOfferView(
        OfferKind.FREE, 1, 0, AllowanceView(4, 3, 0, 0, 0, 0)
    )
    other = SongPassage(SONG.plan_revision, ScriptureRange("edition", 10, 13))
    assert offer(GenerationOfferQuery(other, APPROVAL.revision)) == GenerationOfferView(
        OfferKind.FREE, 1, 0, AllowanceView(4, 4, 0, 0, 0, 0)
    )


@pytest.mark.parametrize(
    ("value", "field"),
    [
        (COMMAND, "approval"),
        (FreeGenerator(Mock()), "generator"),
        (PreviewedGenerator(Mock(), Mock()), "submitter"),
        (GenerationOfferQuery(SONG, APPROVAL.revision), "song"),
        (InspectGenerationQuery(SONG, APPROVAL.revision), "approval"),
        (
            GenerationInspectionView(
                GenerationOfferView(OfferKind.FREE, 1, 0, None),
                GenerationHistoryView(()),
            ),
            "history",
        ),
        (GenerationOfferView(OfferKind.FREE, 1, 0, None), "performances"),
        (AllowanceView(4, 2, 0, 0, 0, 0), "remaining"),
        (request_preview(REQUEST), "lyrics"),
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
        automatic_review=False,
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
    ledger.generation_snapshot.return_value = run, (uncertain,)
    view = InspectGeneration(
        ledger, selected(generator), approvals, {REQUEST.generator}
    )(InspectGenerationQuery(SONG, APPROVAL.revision))
    ledger.generation_snapshot.assert_called_once_with(SONG)
    (entry,) = view.history.entries
    assert entry.progress == result and entry.can_resume
    assert view.offer.allowance == AllowanceView(4, 2, 0, 0, 0, 0)
    generator.submit.assert_called_once()
    generator.retrieve.assert_not_called()
    takes.register_generated_take.assert_not_called()


def test_a_preference_change_after_the_offer_cannot_silently_generate_speech() -> None:
    approvals, ledger, generator, preferences = Mock(), Mock(), Mock(), Mock()
    approvals.latest_arrangement.return_value = APPROVAL
    generator.prepare.return_value = REQUEST
    generator.performance_count.return_value = 1
    generator.identity.return_value = REQUEST.generator
    preferences.current.return_value = REQUEST.generator
    selection = GeneratorSelection(
        preferences, (FreeGenerator(generator),), max_ledger_amount=LEDGER_LIMIT
    )
    offer = GetGenerationOffer(ledger, selection, approvals)
    ledger.run_for_plan.return_value = None
    assert offer(GenerationOfferQuery(SONG, APPROVAL.revision)).performances == 1
    generator.prepare.reset_mock()
    other = GeneratorIdentity("mureka", "song", "mureka-o2")
    preferences.current.return_value = other
    preferences.label.return_value = "Mureka · O2"
    blocked = offer(GenerationOfferQuery(SONG, APPROVAL.revision))
    assert blocked.kind is OfferKind.UNAVAILABLE
    assert blocked.performances == 0
    assert "Mureka · O2" in blocked.refusal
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
    view = request_preview(local)
    assert view.model is None
    assert view.prompt is None
    assert view.engine == "Studio"


def test_inspection_does_not_offer_free_submission_or_reserve_the_preview_count() -> (
    None
):
    ledger, approvals, preference, preparation = Mock(), Mock(), Mock(), Mock()
    ledger.run_for_plan.return_value = None
    approvals.latest_arrangement.return_value = APPROVAL
    identity = GeneratorIdentity("studio", "song", "quartet")
    preference.current.return_value = identity
    preference.label.return_value = "Quartet"
    preparation.identity.return_value = identity
    preparation.prepare.return_value = replace(REQUEST, generator=identity)
    preparation.performance_count.return_value = 2
    selection = GeneratorSelection(
        preference, (PreviewedGenerator(preparation),), max_ledger_amount=LEDGER_LIMIT
    )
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
        "Solo",
        PROMPT,
        "[Verse]\nBegin again today.",
    )
    assert offer.price_billionths is None
    assert offer.kind is OfferKind.INSPECTION_ONLY
    assert not offer.eligible
    assert offer.performances == 2 and "Quartet" in offer.refusal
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
    ledger.generation_snapshot.return_value = (
        run,
        (GenerationProgress(run.run_id, REQUEST, run.operation("earlier")),),
    )
    inspect = InspectGeneration(
        ledger,
        GeneratorSelection(
            preference,
            (PreviewedGenerator(preparation),),
            max_ledger_amount=LEDGER_LIMIT,
        ),
        approvals,
        set(),
    )
    approvals.latest_arrangement.return_value = APPROVAL
    stale = replace(APPROVAL.revision, arrangement_id="earlier")
    blocked = inspect(InspectGenerationQuery(SONG, stale))
    assert "latest approved" in blocked.offer.refusal
    preparation.prepare.assert_not_called()
    preparation.prepare.side_effect = GenerationRejected(
        "Cannot sing simultaneous lines."
    )
    conflict = inspect(InspectGenerationQuery(SONG, APPROVAL.revision))
    assert conflict.offer.refusal == "Cannot sing simultaneous lines."
    for view in (blocked, conflict):
        offer = view.offer
        assert offer.preview is None and offer.performances == 0
        assert offer.allowance == AllowanceView(4, 1, 0, 0, 0, 0)
        (entry,) = view.history.entries
        operation = entry.progress
        assert not entry.can_resume
        assert operation.operation_id == "earlier" and operation.outstanding
    ledger.admit.assert_not_called()


class PricedPair:
    def __init__(self) -> None:
        self.ledger = create_autospec(GenerationLedger, instance=True, spec_set=True)
        self.ledger.run_for_plan.return_value = None
        self.reader = create_autospec(PlanRunReader, instance=True, spec_set=True)
        self.reader.run_for_plan.return_value = None
        self.approvals = Mock()
        self.approvals.latest_arrangement.return_value = APPROVAL
        self.preference = Mock()
        self.preference.current.return_value = REQUEST.generator
        self.preference.label.return_value = "Studio"
        self.preparation = Mock()
        self.preparation.identity.return_value = REQUEST.generator
        self.request = REQUEST
        self.preparation.prepare.side_effect = self.prepare
        self.preparation.performance_count.return_value = 2
        self.provider = Mock()
        self.provider.identity.return_value = REQUEST.generator
        self.provider.preview_price.return_value = RequestPrice(USD(90))
        self.provider.check_price.return_value = RequestPrice(USD(90))
        selection = GeneratorSelection(
            self.preference,
            (PreviewedGenerator(self.preparation, self.provider),),
            max_ledger_amount=LEDGER_LIMIT,
        )
        self.offer = GetGenerationOffer(self.reader, selection, self.approvals)
        self.snapshot = create_autospec(
            GenerationSnapshotReader, instance=True, spec_set=True
        )
        self.editor = InspectGeneration(
            self.snapshot, selection, self.approvals, {REQUEST.generator}
        )
        self.generate = GenerateTakes(self.approvals, self.ledger, selection, Mock())

    def prepare(self, approval: Arrangement) -> GenerationRequest:
        return replace(self.request)

    def inspect(self) -> GenerationOfferView:
        return self.offer(GenerationOfferQuery(SONG, APPROVAL.revision))

    def reply_after_admission(
        self, run: ProductionRun, quote: GenerationQuote, report: GenerationReport
    ) -> None:
        admitted = run.reserve(
            Reservation("request", quote.price, quote.work),
            WorkspaceRecordingStorage(RecordingLimit(None), 0, ()),
        )
        self.ledger.admit.return_value = admitted
        self.provider.submit_quoted.return_value = report, ()
        self.ledger.record_progress.return_value = GenerationProgress(
            run.run_id, quote.request, admitted.operation("request")
        ).advance(report)


def test_a_missing_key_is_a_local_refusal_of_the_exact_pair() -> None:
    pair = PricedPair()
    quote = GenerationQuote(REQUEST, Generation(SONG, 2), RequestPrice(USD(90)))
    run = ProductionRun.create(RunLimits(USD(90), 4, 0))
    pair.ledger.admit.return_value = run
    pair.provider.submit_quoted.side_effect = GenerationRejected("No key")
    command = replace(COMMAND, budget=USD(90), confirmation=pair.inspect().confirmation)
    with pytest.raises(GenerationRejected, match="No key"):
        pair.generate(command)
    pair.ledger.reject_unsubmitted.assert_called_once_with(run.run_id, "request", quote)
    pair.ledger.record_progress.assert_not_called()


def test_an_unreadable_preference_can_block_only_new_work() -> None:
    pair = PricedPair()
    pair.preference.current.side_effect = PreferenceError("Cannot read preference.")
    held = ProductionRun.create(LIMITS).reserve(
        Reservation("original", RequestPrice(USD(0)), Generation(SONG, 1)),
        WorkspaceRecordingStorage(RecordingLimit(None), 0, ()),
    )
    earlier = GenerationProgress(held.run_id, REQUEST, held.operation("original"))
    pair.snapshot.generation_snapshot.return_value = held, (earlier,)
    view = pair.editor(InspectGenerationQuery(SONG, APPROVAL.revision))
    assert not view.offer.eligible
    assert view.offer.refusal == "Cannot read preference."
    assert view.offer.allowance == AllowanceView(4, 3, 0, 0, 0, 0)
    (entry,) = view.history.entries
    assert entry.can_resume and entry.progress.operation_id == "original"
    pair.preparation.prepare.assert_not_called()
    pair.provider.preview_price.assert_not_called()


def test_admission_during_preparation_is_visible_in_both_history_and_the_offer() -> (
    None
):
    pair = PricedPair()
    held = ProductionRun.create(RunLimits(USD(70_000_000), 1, 0)).reserve(
        Reservation("last", RequestPrice(USD(70_000_000)), Generation(SONG, 1)),
        WorkspaceRecordingStorage(RecordingLimit(None), 0, ()),
    )
    earlier = GenerationProgress(held.run_id, REQUEST, held.operation("last"))

    def admit_while_preparing(approval: Arrangement) -> GenerationRequest:
        pair.snapshot.generation_snapshot.return_value = held, (earlier,)
        return REQUEST

    pair.snapshot.generation_snapshot.return_value = None, ()
    pair.preparation.prepare.side_effect = admit_while_preparing
    inspection = pair.editor(InspectGenerationQuery(SONG, APPROVAL.revision))
    assert inspection.history.entries[0].progress.held_billionths == 70_000_000
    offer = inspection.offer
    assert offer.allowance == AllowanceView(1, 0, 70_000_000, 0, 70_000_000, 0)
    assert not offer.confirmation
    assert "attempts" in offer.refusal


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
    assert offer.preview == request_preview(REQUEST)
    assert offer.kind is OfferKind.QUOTED
    assert offer.price_billionths == 90
    assert offer.allowance == AllowanceView(4, 1, 180, 45, 25, 110)
    assert offer.performances == 2
    assert not offer.confirmation
    assert "attempt" in offer.refusal
    pair.provider.preview_price.assert_called_once_with(REQUEST, 2)
    pair.provider.check_price.assert_not_called()
    pair.ledger.admit.assert_not_called()
    pair.provider.submit_quoted.assert_not_called()


@pytest.mark.parametrize(
    ("budget", "attempts", "reason"), [(89, 2, "budget"), (90, 1, "attempts")]
)
def test_a_new_run_must_fit_the_whole_pair_before_checking_the_price(
    budget: int,
    attempts: int,
    reason: str,
) -> None:
    pair = PricedPair()
    offer = pair.inspect()
    with pytest.raises(ValueError, match=reason):
        pair.generate(
            replace(
                COMMAND,
                budget=USD(budget),
                attempts_per_song=attempts,
                confirmation=offer.confirmation,
            )
        )
    pair.provider.check_price.assert_not_called()
    pair.ledger.admit.assert_not_called()


def test_a_competing_hold_stops_a_stale_confirmation_before_checking_the_price() -> (
    None
):
    pair = PricedPair()
    limits = RunLimits(USD(140), 4, 0)
    started = ProductionRun.create(limits)
    pair.reader.run_for_plan.return_value = started
    query = GenerationOfferQuery(SONG, APPROVAL.revision, started.run_id)
    offer = pair.offer(query)
    assert offer.confirmation
    pair.ledger.run_for_plan.return_value = started.reserve(
        Reservation("other", RequestPrice(USD(51)), Generation(SONG, 1)),
        WorkspaceRecordingStorage(RecordingLimit(None), 0, ()),
    )
    with pytest.raises(ValueError, match="budget"):
        pair.generate(
            replace(
                COMMAND,
                budget=USD(140),
                confirmation=offer.confirmation,
                run_id=started.run_id,
            )
        )
    pair.ledger.run_for_plan.assert_called_once_with(
        plan=SONG.plan_revision, run_id=started.run_id
    )
    pair.provider.check_price.assert_not_called()
    pair.ledger.admit.assert_not_called()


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
    pair.ledger.run_for_plan.return_value = original if started else None
    offer = pair.offer(GenerationOfferQuery(SONG, APPROVAL.revision, run_id=run_id))
    assert offer.confirmation and offer.performances == 2
    report = GenerationReport(Evidence(Status.UNCERTAIN))
    pair.reply_after_admission(original, quote, report)
    result = pair.generate(
        replace(
            COMMAND, budget=USD(140), confirmation=offer.confirmation, run_id=run_id
        )
    )
    assert result.outstanding and result.held_billionths == 90
    pair.ledger.admit.assert_called_once_with(
        quote, limits, operation_id="request", run_id=run_id, automatic_review=False
    )
    pair.provider.submit_quoted.assert_called_once_with(
        original.run_id, "request", quote
    )
    pair.ledger.record_progress.assert_called_once_with(
        original.run_id, "request", report
    )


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
            pair.request = replace(REQUEST, lyrics="Changed")
        case "vocal":
            pair.request = replace(REQUEST, lead_vocal="alto")
        case "settings":
            pair.request = replace(REQUEST, settings="Choir")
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


def test_an_unknown_price_does_not_turn_a_paid_route_into_free_generation() -> None:
    pair = PricedPair()
    pair.provider.preview_price.return_value = None
    missing = pair.inspect()
    assert missing.preview and not missing.confirmation and missing.performances == 2
    assert missing.price_billionths is None and "price" in missing.refusal
    with pytest.raises(GenerationRejected, match="unavailable"):
        pair.generate(COMMAND)
    pair.ledger.admit.assert_not_called()


def test_a_price_beyond_the_ledger_range_allows_only_inspection() -> None:
    pair = PricedPair()
    pair.provider.preview_price.return_value = RequestPrice(USD(1_000_000_001))
    offer = pair.inspect()
    assert offer.preview and offer.price_billionths is None
    assert not offer.eligible and offer.confirmation is None
    with pytest.raises(GenerationRejected, match="price"):
        pair.generate(replace(COMMAND, confirmation="stale", budget=USD(2_000_000_000)))
    pair.provider.check_price.assert_not_called()
    pair.ledger.admit.assert_not_called()


def test_a_price_at_the_ledger_limit_cannot_be_revised_one_billionth_higher() -> None:
    pair = PricedPair()
    pair.provider.preview_price.return_value = RequestPrice(USD(1_000_000_000))
    pair.provider.check_price.return_value = RequestPrice(
        USD(1_000_000_001), PriceBasis.ESTIMATE
    )
    initial = pair.inspect()
    assert initial.eligible and initial.confirmation
    with pytest.raises(GenerationRejected, match="Price check unavailable"):
        pair.generate(
            replace(
                COMMAND, confirmation=initial.confirmation, budget=USD(2_000_000_000)
            )
        )
    assert pair.inspect() == initial
    pair.ledger.admit.assert_not_called()
    pair.provider.submit_quoted.assert_not_called()


def test_even_a_zero_quote_requires_confirmation_and_all_its_slots() -> None:
    pair = PricedPair()
    pair.provider.preview_price.return_value = RequestPrice(USD(0))
    pair.provider.check_price.return_value = RequestPrice(USD(0))
    offer = pair.inspect()
    assert offer.eligible and offer.price_billionths == 0 and offer.confirmation
    pair.ledger.admit.side_effect = ValueError("Insufficient attempts")
    with pytest.raises(ValueError, match="attempts"):
        pair.generate(replace(COMMAND, confirmation=offer.confirmation))
    pair.ledger.admit.assert_called_once_with(
        GenerationQuote(REQUEST, Generation(SONG, 2), RequestPrice(USD(0))),
        LIMITS,
        operation_id="request",
        run_id=None,
        automatic_review=False,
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
    updated = pair.inspect()
    assert updated.price_billionths == 90 and updated.price_basis == "estimate"
    assert updated.confirmation and updated.confirmation != initial.confirmation
    pair.request = replace(REQUEST, lyrics="Different words")
    with pytest.raises(GenerationRejected, match="Inspect"):
        pair.generate(replace(stale, confirmation=updated.confirmation))
    assert pair.inspect().price_basis == "maximum"
    pair.provider.check_price.assert_called_once_with(REQUEST, 2)
    pair.ledger.admit.assert_not_called()


def test_reauthorizing_the_same_input_uses_the_revised_estimate() -> None:
    pair = PricedPair()
    initial = pair.inspect()
    revised = RequestPrice(USD(91), PriceBasis.ESTIMATE)
    pair.provider.check_price.return_value = revised
    first = replace(COMMAND, budget=USD(140), confirmation=initial.confirmation)
    with pytest.raises(GenerationRejected, match="Price changed"):
        pair.generate(first)

    offer = pair.inspect()
    assert offer.confirmation and offer.price_billionths == 91
    quote = GenerationQuote(REQUEST, Generation(SONG, 2), revised)
    run = ProductionRun.create(RunLimits(USD(140), 4, 0))
    pair.reply_after_admission(
        run, quote, GenerationReport(Evidence(Status.ACCEPTED), ())
    )
    result = pair.generate(replace(first, confirmation=offer.confirmation))
    assert result.calculated_billionths == 91 and result.price_basis == "estimate"
    pair.provider.submit_quoted.assert_called_once_with(run.run_id, "request", quote)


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


@pytest.mark.parametrize(
    ("first", "second"),
    [
        ("free", "free"),
        ("preview", "preview"),
        ("quoted", "quoted"),
        ("free", "preview"),
        ("quoted", "free"),
        ("preview", "quoted"),
    ],
)
def test_one_identity_cannot_be_registered_twice(first: str, second: str) -> None:
    def option(kind: str) -> FreeGenerator | PreviewedGenerator:
        prepare, submit = Mock(), Mock()
        prepare.identity.return_value = replace(REQUEST.generator)
        submit.identity.return_value = replace(REQUEST.generator)
        if kind == "free":
            return FreeGenerator(prepare)
        return PreviewedGenerator(prepare, submit if kind == "quoted" else None)

    with pytest.raises(ValueError, match="Duplicate generator"):
        GeneratorSelection(
            Mock(), (option(first), option(second)), max_ledger_amount=LEDGER_LIMIT
        )


def test_a_quote_cannot_come_from_another_provider_of_the_same_model() -> None:
    prepare, submit = Mock(), Mock()
    prepare.identity.return_value = GeneratorIdentity("one", "song", "o2")
    submit.identity.return_value = GeneratorIdentity("two", "song", "o2")
    with pytest.raises(ValueError, match="submitter"):
        GeneratorSelection(
            Mock(),
            (PreviewedGenerator(prepare, submit),),
            max_ledger_amount=LEDGER_LIMIT,
        )
