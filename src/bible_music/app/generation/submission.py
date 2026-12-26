"""Authorize a quoted job at the last safe point before sending."""

from abc import ABC, abstractmethod
from collections.abc import Callable
from typing import final

from bible_music.domain.generation_progress import GenerationReport
from bible_music.domain.generation_request import GeneratedPerformance
from bible_music.domain.production_run import Evidence, GenerationQuote, Status

from .errors import GenerationRejected, RecoveryFailed
from .ports.outbound import SubmissionAuthority


class QuotedJobSubmission(ABC):
    def __init__(self, authority: SubmissionAuthority) -> None:
        self._authority = authority

    @abstractmethod
    def _prepare_job(self, quote: GenerationQuote) -> Callable[[], str]:
        """Validate and obtain access locally. Return a send that verifies the job ID.

        After sending, only proof of no work and no charge permits GenerationRejected.
        An inconclusive exchange raises RecoveryFailed.
        """

    @final
    def submit_quoted(
        self, run_id: str, operation_id: str, quote: GenerationQuote
    ) -> tuple[GenerationReport, tuple[GeneratedPerformance, ...]]:
        try:
            send = self._prepare_job(quote)
        except RecoveryFailed as error:
            raise GenerationRejected(str(error)) from error
        self._authority.begin_submission(run_id, operation_id, quote)
        try:
            evidence = Evidence(Status.ACCEPTED, send())
        except GenerationRejected:
            evidence = Evidence(Status.REJECTED)
        except RecoveryFailed:
            evidence = Evidence(Status.UNCERTAIN)
        return GenerationReport(evidence), ()
