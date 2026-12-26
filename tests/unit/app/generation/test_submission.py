from collections.abc import Callable
from unittest.mock import Mock

import pytest

from bible_music.app.generation.errors import GenerationRejected, RecoveryFailed
from bible_music.app.generation.ports.outbound import SubmissionAuthority
from bible_music.app.generation.submission import QuotedJobSubmission
from bible_music.domain.arrangement import ArrangementRevision
from bible_music.domain.generation_progress import GenerationProgress, GenerationReport
from bible_music.domain.generation_request import GenerationRequest, GeneratorIdentity
from bible_music.domain.production_run import (
    Evidence,
    Generation,
    GenerationQuote,
    PaidOperation,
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

SONG = SongPassage(PassagePlanRevision("plan", "1"), ScriptureRange("edition", 0, 1))
QUOTE = GenerationQuote(
    GenerationRequest(
        ArrangementRevision("music", "1"),
        GeneratorIdentity("studio", "duo"),
        "Sing.",
        None,
        "Two choices",
    ),
    Generation(SONG, 2),
    RequestPrice(USD(0)),
)


class Studio(QuotedJobSubmission):
    def __init__(self, authority: SubmissionAuthority) -> None:
        super().__init__(authority)
        self.prepare = Mock()
        self.send = Mock(return_value="job")

    def _prepare_job(self, quote: GenerationQuote) -> Callable[[], str]:
        self.prepare(quote)
        return self.send


def test_a_provider_must_supply_preparation_and_inherit_the_submission_guard() -> None:
    with pytest.raises(TypeError, match="abstract"):
        QuotedJobSubmission(Mock(spec=SubmissionAuthority))
    # The public method is final for type checkers. Python allows overrides at runtime.
    assert Studio.submit_quoted.__final__


def test_a_zero_quote_needs_permission_between_preparation_and_send() -> None:
    authority = Mock(spec=SubmissionAuthority)
    studio = Studio(authority)

    def commit(run_id: str, operation_id: str, quote: GenerationQuote) -> None:
        studio.prepare.assert_called_once_with(QUOTE)
        studio.send.assert_not_called()
        assert (run_id, operation_id, quote) == ("run", "pair", QUOTE)

    authority.begin_submission.side_effect = commit
    result = studio.submit_quoted("run", "pair", QUOTE)
    authority.begin_submission.assert_called_once()
    studio.send.assert_called_once_with()
    assert result == (GenerationReport(Evidence(Status.ACCEPTED, "job")), ())


def test_unavailable_access_is_a_local_refusal_before_any_send() -> None:
    authority = Mock(spec=SubmissionAuthority)
    studio = Studio(authority)
    studio.prepare.side_effect = RecoveryFailed("Restore the key")
    with pytest.raises(GenerationRejected, match="Restore the key"):
        studio.submit_quoted("run", "pair", QUOTE)
    authority.begin_submission.assert_not_called()
    studio.send.assert_not_called()


def test_losing_the_reply_is_uncertainty_without_a_second_send() -> None:
    authority = Mock(spec=SubmissionAuthority)
    studio = Studio(authority)
    studio.send.side_effect = RecoveryFailed("No trustworthy reply")
    report, _ = studio.submit_quoted("run", "pair", QUOTE)
    assert report == GenerationReport(Evidence(Status.UNCERTAIN))
    authority.begin_submission.assert_called_once_with("run", "pair", QUOTE)
    studio.send.assert_called_once_with()


def test_confirmed_refusal_after_sending_is_provider_evidence() -> None:
    studio = Studio(Mock(spec=SubmissionAuthority))
    studio.send.side_effect = GenerationRejected("Confirmed no work and no charge")
    report, _ = studio.submit_quoted("run", "pair", QUOTE)
    assert report == GenerationReport(Evidence(Status.REJECTED))
    studio.send.assert_called_once_with()


def test_interruption_after_commit_prevents_even_a_fresh_caller_from_sending() -> None:
    saved = GenerationProgress(
        "run",
        QUOTE.request,
        PaidOperation(Reservation("pair", QUOTE.price, QUOTE.work)),
    )

    def interrupt_after_commit(
        run_id: str, operation_id: str, quote: GenerationQuote
    ) -> None:
        nonlocal saved
        saved = saved.begin_submission(quote)
        raise InterruptedError("Workspace closed")

    authority = Mock(spec=SubmissionAuthority)
    authority.begin_submission.side_effect = interrupt_after_commit
    original = Studio(authority)
    with pytest.raises(InterruptedError, match="Workspace closed"):
        original.submit_quoted("run", "pair", QUOTE)
    original.send.assert_not_called()
    assert saved.operation.evidence == Evidence(Status.UNCERTAIN)
    reopened = Studio(authority)
    with pytest.raises(ValueError, match="fresh reservation"):
        reopened.submit_quoted("run", "pair", QUOTE)
    reopened.send.assert_not_called()
