from dataclasses import FrozenInstanceError, replace

import pytest

from bible_music.domain.arrangement import ArrangementRevision
from bible_music.domain.generation_progress import (
    GenerationProgress,
    GenerationReport,
    Recording,
)
from bible_music.domain.generation_request import GenerationRequest, GeneratorIdentity
from bible_music.domain.production_run import (
    Evidence,
    Generation,
    GenerationQuote,
    PaidOperation,
    PriceBasis,
    RequestPrice,
    Reservation,
    Status,
)
from bible_music.domain.scripture import (
    PassagePlanRevision,
    ScriptureRange,
    SongPassage,
)
from bible_music.domain.usd import USD

pytestmark = [pytest.mark.unit, pytest.mark.q2]
SONG = SongPassage(PassagePlanRevision("plan", "1"), ScriptureRange("test", 0, 2))
REQUEST = GenerationRequest(
    ArrangementRevision("music", "1"),
    GeneratorIdentity("local", "Studio"),
    "Sing together.",
    None,
    "Solo",
)
PAIR = GenerationProgress(
    "run",
    REQUEST,
    PaidOperation(Reservation("pair", RequestPrice(USD(300)), Generation(SONG, 2))),
)
SETTLED = Evidence(Status.SETTLED, "job", USD(175))
QUOTE = GenerationQuote(REQUEST, Generation(SONG, 2), RequestPrice(USD(300)))


def test_a_settled_pair_can_still_have_a_recording_to_retrieve() -> None:
    assert PAIR.needs_report
    settled = PAIR.advance(GenerationReport(SETTLED, ("first", "second", "first")))
    assert settled.operation.evidence == SETTLED
    assert settled.pending == ("first", "second")
    assert not settled.needs_report
    partial = replace(
        settled, recordings=(Recording("first", take_id="one"), Recording("second"))
    )
    assert partial.pending == ("second",)
    assert partial.outstanding
    assert partial.advance(GenerationReport(SETTLED, ("second", "first"))) == partial


def test_a_settlement_can_precede_the_final_result_list() -> None:
    settled = PAIR.advance(GenerationReport(SETTLED))
    assert settled.needs_report and settled.outstanding
    empty = settled.advance(GenerationReport(None, ()))
    assert empty.recordings == ()
    assert not empty.outstanding
    assert empty.operation.evidence == SETTLED
    with pytest.raises(ValueError, match="result"):
        empty.advance(GenerationReport(None, ("unexpected",)))


def test_a_refusal_needs_no_follow_up() -> None:
    refused = PAIR.advance(GenerationReport(Evidence(Status.REJECTED)))
    assert not refused.outstanding


@pytest.mark.parametrize(
    ("report", "reason"),
    [
        (GenerationReport(None, ("first",)), "accepted"),
        (GenerationReport(Evidence(Status.REJECTED), ("first",)), "accepted"),
        (GenerationReport(SETTLED, ("first", "second", "third")), "choices"),
        (GenerationReport(SETTLED, ("  ",)), "identity"),
    ],
)
def test_invalid_results_cannot_be_registered(
    report: GenerationReport, reason: str
) -> None:
    with pytest.raises(ValueError, match=reason):
        PAIR.advance(report)


def test_a_receipt_is_optional_after_saving_or_losing_every_original() -> None:
    accepted = PAIR.advance(
        GenerationReport(Evidence(Status.ACCEPTED, "job"), ("a", "b"))
    )
    finished = replace(
        accepted,
        recordings=(Recording("a", "take"), Recording("b", unavailable="Expired")),
    )
    assert finished.pending == ()
    assert not finished.outstanding and not finished.needs_report
    assert finished.operation.held == USD(0)
    assert finished.operation.calculated == USD(300)
    assert finished.operation.evidence.charge is None
    settled = finished.advance(
        GenerationReport(Evidence(Status.SETTLED, charge=USD(175)))
    )
    assert settled.operation.evidence == SETTLED
    assert settled.recordings == finished.recordings
    assert not settled.outstanding
    with pytest.raises(ValueError, match="Conflicting provider job"):
        finished.advance(GenerationReport(Evidence(Status.SETTLED, "other", USD(175))))


def test_a_different_kind_of_billable_work_cannot_describe_generation() -> None:
    from bible_music.domain.production_run import ArtistRequest

    with pytest.raises(ValueError, match="generation"):
        replace(
            PAIR,
            operation=PaidOperation(
                Reservation("artist", RequestPrice(USD(0)), ArtistRequest())
            ),
        )


def test_a_saved_recording_cannot_also_be_unavailable() -> None:
    with pytest.raises(ValueError, match="saved"):
        Recording("x", "original", "expired")


@pytest.mark.parametrize(
    ("value", "field"),
    [
        (PAIR, "operation"),
        (GenerationReport(SETTLED), "evidence"),
        (Recording("first"), "take_id"),
    ],
)
def test_saved_progress_is_an_immutable_snapshot(value: object, field: str) -> None:
    with pytest.raises(FrozenInstanceError):
        setattr(value, field, getattr(value, field))


def test_a_later_status_check_cannot_drop_or_replace_a_known_result() -> None:
    pair = PAIR.advance(GenerationReport(SETTLED, ("a", "b")))
    for changed in (("a",), ("a", "different")):
        with pytest.raises(ValueError, match="result"):
            pair.advance(GenerationReport(None, changed))


def test_a_reloaded_request_can_begin_submission_on_the_same_terms() -> None:
    reloaded = replace(PAIR, request=replace(REQUEST))
    sending = reloaded.begin_submission(QUOTE)
    assert sending.operation.evidence == Evidence(Status.UNCERTAIN)
    assert sending.operation.held == USD(300)
    assert sending.needs_report
    assert sending.advance(GenerationReport(SETTLED)) == PAIR.advance(
        GenerationReport(SETTLED)
    )


@pytest.mark.parametrize(
    "changed",
    [
        replace(QUOTE, price=RequestPrice(USD(299))),
        replace(QUOTE, price=RequestPrice(USD(300), PriceBasis.ESTIMATE)),
        replace(QUOTE, work=Generation(SONG, 1)),
        replace(QUOTE, request=replace(REQUEST, lyrics="Other words")),
    ],
)
def test_a_changed_quote_cannot_begin_submission(changed: GenerationQuote) -> None:
    with pytest.raises(ValueError, match="quote"):
        PAIR.begin_submission(changed)


@pytest.mark.parametrize(
    "evidence",
    [
        Evidence(Status.UNCERTAIN),
        Evidence(Status.REJECTED),
        Evidence(Status.ACCEPTED),
        SETTLED,
    ],
)
def test_only_a_fresh_reservation_can_begin_submission(evidence: Evidence) -> None:
    progress = PAIR.advance(GenerationReport(evidence))
    with pytest.raises(ValueError, match="fresh reservation"):
        progress.begin_submission(QUOTE)


@pytest.mark.parametrize("final", [(), ("only",)])
def test_an_accepted_pair_costs_the_full_price_even_when_fewer_recordings_arrive(
    final: tuple[str, ...],
) -> None:
    job = PAIR.advance(GenerationReport(Evidence(Status.ACCEPTED, "job")))
    assert job.needs_report and job.outstanding
    results = job.advance(GenerationReport(None, final))
    assert results.operation.calculated == USD(300)
    assert results.operation.held == USD(0)
    assert results.pending == final and results.outstanding == bool(final)
    assert not results.needs_report
