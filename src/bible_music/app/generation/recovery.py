"""Select outstanding purchases for automatic recovery in one workspace."""

from collections.abc import Callable, Container
from math import ceil

from bible_music.domain.generation_progress import GenerationProgress
from bible_music.domain.generation_request import GeneratorIdentity

from .commands import RecoverDueGenerationCommand
from .generation import ResumeGeneration
from .ports.outbound import GenerationRecords, RecoveryScheduleReader
from .queries import RecoveryScheduleQuery
from .views import DueGenerationView, RecoveryCheckView, RecoveryScheduleView


class GetRecoverySchedule:
    """For eligible jobs with deadlines d, due(t) = {job | d(job) <= t}.

    The next wake-up is the minimum strictly future deadline, rounded up
    to milliseconds. An absent deadline excludes a job until intervention.
    The schedule is a snapshot. Recheck eligibility before acting on it.
    """

    def __init__(
        self,
        reader: RecoveryScheduleReader,
        automatic: Container[GeneratorIdentity],
        now: Callable[[], float],
    ) -> None:
        self._reader = reader
        self._automatic = automatic
        self._now = now

    def _deadline(self, progress: GenerationProgress) -> float | None:
        if (
            not progress.outstanding
            or progress.operation.evidence.job_id is None
            or progress.request.generator not in self._automatic
        ):
            return None
        return self._reader.next_automatic_check(
            progress.run_id, progress.operation.reservation.operation_id
        )

    def __call__(self, query: RecoveryScheduleQuery) -> RecoveryScheduleView:
        checks = []
        for progress in self._reader.outstanding_generations():
            deadline = self._deadline(progress)
            if deadline is not None:
                checks.append(
                    (
                        deadline,
                        progress.run_id,
                        progress.operation.reservation.operation_id,
                    )
                )
        due = []
        now = self._now()
        for deadline, run, operation in sorted(checks):
            if deadline > now:
                return RecoveryScheduleView(tuple(due), ceil(deadline * 1000))
            due.append(DueGenerationView(run, operation))
        return RecoveryScheduleView(tuple(due), None)

    def is_due(self, progress: GenerationProgress) -> bool:
        deadline = self._deadline(progress)
        return deadline is not None and deadline <= self._now()


class RecoverDueGeneration:
    def __init__(
        self,
        records: GenerationRecords,
        schedule: GetRecoverySchedule,
        resume: ResumeGeneration,
    ) -> None:
        self._records = records
        self._schedule = schedule
        self._resume = resume

    def __call__(self, command: RecoverDueGenerationCommand) -> RecoveryCheckView:
        progress = self._records.progress(command.run_id, command.operation_id)
        if not self._schedule.is_due(progress):
            return RecoveryCheckView(None)
        return RecoveryCheckView(self._resume.resume(progress))
