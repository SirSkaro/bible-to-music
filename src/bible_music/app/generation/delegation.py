"""Inspect and exercise the producer's bounded authority one request at a time."""

from dataclasses import astuple, replace
from hashlib import sha256
from json import dumps

from bible_music.domain.production_objective import BatchAuthority
from bible_music.domain.production_run import GenerationQuote, ProductionRun, RunLimits

from .commands import (
    CommissionNextRequestCommand,
    DelegateBatchCommand,
    InterveneInBatchCommand,
)
from .errors import GenerationRejected
from .generation import (
    GeneratorSelection,
    _approved,
    _perform,
    _Proposal,
    _propose,
    _Submission,
)
from .mapping.generation import (
    batch_authority,
    batch_inspection,
    generation_offer,
    request_preview,
)
from .ports.outbound import (
    ApprovedArrangementReader,
    BatchControl,
    BatchLedger,
    BatchReader,
    TakeRegistration,
)
from .queries import InspectBatchQuery
from .views import (
    BatchAuthorityView,
    BatchInspectionView,
    GenerationProgressView,
    OfferKind,
)


def _consent(objective_id: str, terms: GenerationQuote) -> str:
    return sha256(
        dumps(("delegate", objective_id, astuple(terms))).encode()
    ).hexdigest()


class InspectBatch:
    def __init__(
        self,
        approvals: ApprovedArrangementReader,
        reader: BatchReader,
        selection: GeneratorSelection,
    ) -> None:
        self._approvals = approvals
        self._reader = reader
        self._selection = selection

    def _proposal(self, batch: BatchAuthority) -> _Proposal:
        if batch.terms and batch.restriction:
            return _Proposal(
                OfferKind.INSPECTION_ONLY,
                batch.terms.work.choices,
                refusal=batch.restriction,
            )
        objective = batch.objective
        return _propose(
            self._selection, self._approvals, objective.song, objective.approval
        )

    def __call__(self, query: InspectBatchQuery) -> BatchInspectionView:
        batch, run = self._reader.batch_snapshot(query.song, query.objective_id)
        proposal = self._proposal(batch)
        terms = batch.terms or proposal.quote
        refusal = proposal.refusal
        confirmation = None
        if proposal.quote is not None:
            try:
                current = batch if batch.terms else batch.delegate(proposal.quote)
                ceiling = current.require_proposal(proposal.quote)
                if run is not None:
                    run.require_capacity(ceiling)
                if batch.terms is None:
                    confirmation = _consent(query.objective_id, proposal.quote)
            except ValueError as error:
                refusal = str(error)
        offer = generation_offer(
            run,
            query.song,
            terms.work.choices if terms else proposal.performances,
            terms.price if terms else None,
            proposal.kind,
            refusal,
            request_preview(batch.terms.request) if batch.terms else proposal.preview,
            confirmation,
        )
        return batch_inspection(batch, offer)


class _Commission:
    def __init__(
        self,
        approvals: ApprovedArrangementReader,
        ledger: BatchLedger,
        selection: GeneratorSelection,
        takes: TakeRegistration,
    ) -> None:
        self._approvals = approvals
        self._ledger = ledger
        self._selection = selection
        self._takes = takes

    def _prepare(self, batch: BatchAuthority) -> _Submission:
        objective = batch.objective
        approval = _approved(self._approvals, objective.song, objective.approval)
        return self._selection.submission(objective.song, approval)

    def _commission(
        self,
        batch: BatchAuthority,
        operation_id: str,
        submission: _Submission,
        limits: RunLimits,
        run: ProductionRun | None,
        *,
        delegation: GenerationQuote | None,
    ) -> GenerationProgressView:
        ceiling = batch.require_proposal(submission.quote)
        (run or limits).require_capacity(ceiling)
        checked = (
            submission.check_price() if submission.check_price else submission.quote
        )
        batch.require_request(checked)
        admitted = self._ledger.admit_delegated(
            checked,
            limits,
            operation_id,
            objective_id=batch.objective.objective_id,
            delegation=delegation,
        )
        return _perform(
            admitted,
            operation_id,
            replace(submission, quote=checked),
            self._ledger,
            self._takes,
        )


class DelegateBatch(_Commission):
    def __call__(self, command: DelegateBatchCommand) -> GenerationProgressView:
        batch, run = self._ledger.batch_snapshot(command.song, command.objective_id)
        limits = RunLimits(command.budget, command.attempts_per_song, 0)
        submission = self._prepare(batch)
        terms = submission.quote
        if command.confirmation != _consent(command.objective_id, terms):
            raise GenerationRejected(
                "Batch terms changed. Inspect the objective again."
            )
        return self._commission(
            batch.delegate(terms),
            command.operation_id,
            submission,
            limits,
            run,
            delegation=terms,
        )


class CommissionNextRequest(_Commission):
    def __call__(self, command: CommissionNextRequestCommand) -> GenerationProgressView:
        batch, run = self._ledger.batch_snapshot(command.song, command.objective_id)
        if run is None or batch.terms is None:
            raise GenerationRejected("Delegate the batch first.")
        return self._commission(
            batch,
            command.operation_id,
            self._prepare(batch),
            run.limits,
            run,
            delegation=None,
        )


class InterveneInBatch:
    def __init__(self, control: BatchControl) -> None:
        self._control = control

    def __call__(self, command: InterveneInBatchCommand) -> BatchAuthorityView:
        return batch_authority(
            self._control.intervene(command.song, command.objective_id, command.action)
        )
