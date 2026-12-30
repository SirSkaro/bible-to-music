"""Translate between arrangement presentation and the application ports."""

from collections.abc import Callable
from typing import Optional
from uuid import uuid4

from bible_music.app.arranging.commands import (
    ApproveArrangementCommand,
    PreviewArrangementCommand,
)
from bible_music.app.arranging.errors import ArrangementStorageError
from bible_music.app.arranging.ports.inbound import (
    ApproveArrangementPort,
    LatestArrangementPort,
    PreviewArrangementPort,
)
from bible_music.app.arranging.queries import LatestArrangementQuery
from bible_music.app.arranging.views import ArrangementView, DirectionView
from bible_music.app.generation.commands import (
    CommissionNextRequestCommand,
    DelegateBatchCommand,
    GenerateTakesCommand,
    InterveneInBatchCommand,
    ResumeGenerationCommand,
)
from bible_music.app.generation.errors import GenerationFailed, GenerationRejected
from bible_music.app.generation.ports.inbound import (
    CommissionNextRequestPort,
    DelegateBatchPort,
    GenerateTakesPort,
    InspectBatchPort,
    InspectGenerationPort,
    InterveneInBatchPort,
    ResumeGenerationPort,
)
from bible_music.app.generation.queries import InspectBatchQuery, InspectGenerationQuery
from bible_music.app.generation.views import (
    AllowanceView,
    GenerationOfferView,
    GenerationProgressView,
    RequestPreviewView,
)
from bible_music.app.production_objectives.commands import (
    SaveProductionObjectiveCommand,
)
from bible_music.app.production_objectives.errors import ObjectiveStorageError
from bible_music.app.production_objectives.ports.inbound import (
    InspectProductionObjectivePort,
    SaveProductionObjectivePort,
)
from bible_music.app.production_objectives.queries import (
    InspectProductionObjectiveQuery,
)
from bible_music.app.production_objectives.views import (
    GeneratorView,
    ProductionObjectiveView,
)
from bible_music.app.production_runs.errors import ProductionRunStorageError
from bible_music.app.settings.errors import PreferenceError
from bible_music.app.take_review.errors import TakeReviewStorageError
from bible_music.domain.arrangement import ArrangementRevision
from bible_music.domain.creative_direction import (
    Authority,
    Direction,
    Latitude,
    ProducerBrief,
)
from bible_music.domain.generation_request import GeneratorIdentity
from bible_music.domain.production_objective import BatchIntervention
from bible_music.domain.scripture import SongPassage
from bible_music.domain.usd import USD

from .arrangement_presenter import (
    Arrangement,
    Brief,
    Placement,
)
from .arrangement_presenter import Direction as PresentedDirection
from .background import BackgroundGateway
from .generation_presenter import (
    Allowance,
    GenerationConsent,
    GenerationInspection,
    GenerationResult,
    HistoryEntry,
    Offer,
    RequestPreview,
)
from .objective_presenter import (
    Batch,
    BatchOffer,
    DelegationConsent,
    Generator,
    ObjectiveInspection,
)
from .workspace_recovery import WorkspaceRecovery


class QtArrangementGateway(BackgroundGateway):
    def __init__(
        self,
        preview: PreviewArrangementPort,
        approve: ApproveArrangementPort,
        latest: LatestArrangementPort,
        inspect_generation: InspectGenerationPort,
        generate: GenerateTakesPort,
        resume: ResumeGenerationPort,
        recovery: Optional[WorkspaceRecovery] = None,
        *,
        inspect_objective: InspectProductionObjectivePort,
        save_objective: SaveProductionObjectivePort,
        inspect_batch: InspectBatchPort,
        delegate_batch: DelegateBatchPort,
        intervene: InterveneInBatchPort,
        commission_next: CommissionNextRequestPort,
    ) -> None:
        super().__init__(
            (
                ValueError,
                ArrangementStorageError,
                ProductionRunStorageError,
                PreferenceError,
                ObjectiveStorageError,
                TakeReviewStorageError,
                GenerationRejected,
                GenerationFailed,
            ),
            "The arrangement operation failed. See the log for details.",
        )
        self._preview = preview
        self._approve = approve
        self._latest = latest
        self._inspect_generation = inspect_generation
        self._generate = generate
        self._resume = resume
        self._recovery = recovery
        self._inspect_objective = inspect_objective
        self._save_objective = save_objective
        self._inspect_batch = inspect_batch
        self._delegate_batch = delegate_batch
        self._intervene = intervene
        self._commission_next = commission_next

    def _objective(
        self,
        song: SongPassage,
        preferred: Generator,
        saved: Optional[ProductionObjectiveView],
    ) -> ObjectiveInspection:
        if saved is None:
            return ObjectiveInspection(preferred, None)
        offer = self._batch_offer(song, saved.objective_id)
        return ObjectiveInspection(preferred, _batch(saved), offer)

    def _batch_offer(self, song: SongPassage, objective_id: str) -> BatchOffer:
        view = self._inspect_batch(InspectBatchQuery(song, objective_id))
        authority = view.authority
        return BatchOffer(
            authority.objective_id,
            authority.commissioned,
            authority.held,
            authority.remaining,
            authority.delegated,
            _offer(view.offer),
            authority.interventions,
            authority.closed,
        )

    def intervene(
        self,
        song: SongPassage,
        objective_id: str,
        action: str,
        saved: Callable[[BatchOffer], None],
        failed: Callable[[str], None],
    ) -> None:
        command = InterveneInBatchCommand(song, objective_id, BatchIntervention(action))

        def change() -> BatchOffer:
            receipt = self._intervene(command)
            return self._batch_offer(song, receipt.objective_id)

        self._perform(change, saved, failed)

    def inspect_objective(
        self,
        song: SongPassage,
        loaded: Callable[[ObjectiveInspection], None],
        failed: Callable[[str], None],
    ) -> None:
        def read() -> ObjectiveInspection:
            view = self._inspect_objective(InspectProductionObjectiveQuery(song))
            return self._objective(song, _generator(view.preferred), view.saved)

        self._perform(read, loaded, failed)

    def save_objective(
        self,
        song: SongPassage,
        draft: Batch,
        saved: Callable[[ObjectiveInspection], None],
        failed: Callable[[str], None],
    ) -> None:
        command = SaveProductionObjectiveCommand(
            song,
            ArrangementRevision(draft.arrangement_id, draft.revision),
            GeneratorIdentity(*draft.generator),
            draft.count,
            draft.automatic_review,
        )
        self._perform(
            lambda: self._objective(
                song, draft.generator, self._save_objective(command)
            ),
            saved,
            failed,
        )

    def inspect_generation(
        self,
        song: SongPassage,
        approval: Arrangement,
        loaded: Callable[[GenerationInspection], None],
        failed: Callable[[str], None],
    ) -> None:
        def read() -> GenerationInspection:
            revision = ArrangementRevision(approval.arrangement_id, approval.revision)
            inspection = self._inspect_generation(
                InspectGenerationQuery(song, revision)
            )
            return GenerationInspection(
                offer=_offer(inspection.offer),
                operations=tuple(
                    HistoryEntry(
                        result=present_operation(entry.progress),
                        can_resume=entry.can_resume,
                    )
                    for entry in inspection.history.entries
                ),
            )

        self._perform(read, loaded, failed)

    def generate(
        self,
        song: SongPassage,
        approval: Arrangement,
        consent: GenerationConsent,
        saved: Callable[[GenerationResult], None],
        failed: Callable[[str], None],
    ) -> None:
        revision = ArrangementRevision(approval.arrangement_id, approval.revision)
        command = GenerateTakesCommand(
            approval=revision,
            song=song,
            attempts_per_song=consent.attempts_per_song,
            operation_id=uuid4().hex,
            budget=USD(consent.budget_billionths),
            confirmation=consent.confirmation,
            automatic_review=consent.automatic_review,
        )

        self._submit(lambda: self._generate(command), saved, failed)

    def delegate_batch(
        self,
        song: SongPassage,
        consent: DelegationConsent,
        saved: Callable[[GenerationResult], None],
        failed: Callable[[str], None],
    ) -> None:
        command = DelegateBatchCommand(
            song,
            consent.objective_id,
            uuid4().hex,
            consent.attempts_per_song,
            USD(consent.budget_billionths),
            consent.confirmation,
        )
        self._submit(lambda: self._delegate_batch(command), saved, failed)

    def commission_next(
        self,
        song: SongPassage,
        objective_id: str,
        saved: Callable[[GenerationResult], None],
        failed: Callable[[str], None],
    ) -> None:
        command = CommissionNextRequestCommand(song, objective_id, uuid4().hex)
        self._submit(lambda: self._commission_next(command), saved, failed)

    def _submit(
        self,
        action: Callable[[], GenerationProgressView],
        saved: Callable[[GenerationResult], None],
        failed: Callable[[str], None],
    ) -> None:
        def submitted(result: GenerationResult) -> None:
            if self._recovery:
                self._recovery.wake()
            saved(result)

        self._perform(lambda: present_operation(action()), submitted, failed)

    def resume(
        self,
        run_id: str,
        operation_id: str,
        saved: Callable[[GenerationResult], None],
        failed: Callable[[str], None],
    ) -> None:
        command = ResumeGenerationCommand(run_id, operation_id)
        recovery = self._recovery
        if recovery and not recovery.begin_manual((run_id, operation_id)):
            failed("Already recovering this request.")
            return

        def finish[T](callback: Callable[[T], None]) -> Callable[[T], None]:
            def deliver(value: T) -> None:
                if recovery:
                    recovery.end_manual()
                callback(value)

            return deliver

        self._perform(
            lambda: present_operation(self._resume(command)),
            finish(saved),
            finish(failed),
        )

    def latest(
        self,
        song: SongPassage,
        loaded: Callable[[Optional[Arrangement]], None],
        failed: Callable[[str], None],
    ) -> None:
        def read() -> Optional[Arrangement]:
            latest = self._latest(LatestArrangementQuery(song)).arrangement
            return _present(latest) if latest else None

        self._perform(read, loaded, failed)

    def preview(
        self,
        song: SongPassage,
        brief: Brief,
        proposed: Callable[[Arrangement], None],
        failed: Callable[[str], None],
    ) -> None:
        def preview() -> Arrangement:
            directions = ProducerBrief(
                _direction(brief.structure),
                _direction(brief.genre),
                _direction(brief.prompt),
                Latitude(brief.latitude),
                brief.refrain,
            )
            return _present(self._preview(PreviewArrangementCommand(song, directions)))

        self._perform(preview, proposed, failed)

    def approve(
        self,
        song: SongPassage,
        arrangement_id: str,
        saved: Callable[[Arrangement], None],
        failed: Callable[[str], None],
    ) -> None:
        command = ApproveArrangementCommand(song, arrangement_id)
        self._perform(lambda: _present(self._approve(command)), saved, failed)


def _offer(view: GenerationOfferView) -> Offer:
    return Offer(
        kind=view.kind.value,
        performances=view.performances,
        price_billionths=view.price_billionths,
        allowance=_allowance(view.allowance) if view.allowance else None,
        refusal=None if view.eligible else view.refusal or "Generation unavailable.",
        preview=_preview(view.preview) if view.preview else None,
        confirmation=view.confirmation,
        price_basis=view.price_basis,
    )


def _allowance(view: AllowanceView) -> Allowance:
    return Allowance(
        limit=view.attempts_per_song,
        remaining=view.remaining,
        budget_billionths=view.budget_billionths,
        settled_billionths=view.settled_billionths,
        reserved_billionths=view.reserved_billionths,
        available_billionths=view.available_billionths,
        calculated_billionths=view.calculated_billionths,
        overrun_billionths=view.overrun_billionths,
    )


def _preview(view: RequestPreviewView) -> RequestPreview:
    return RequestPreview(
        arrangement_id=view.arrangement_id,
        revision=view.revision,
        provider=view.provider,
        engine=view.engine,
        model=view.model,
        settings=view.settings,
        prompt=view.prompt,
        lyrics=view.lyrics,
    )


def present_operation(view: GenerationProgressView) -> GenerationResult:
    return GenerationResult(
        run_id=view.run_id,
        operation_id=view.operation_id,
        arrangement_id=view.arrangement_id,
        revision=view.revision,
        performances=view.performances,
        status=view.status,
        held_billionths=view.held_billionths,
        charge_billionths=view.charge_billionths,
        awaiting_results=view.awaiting_results,
        pending=len(view.pending),
        take_ids=view.take_ids,
        failures=view.failures,
        outstanding=view.outstanding,
        calculated_billionths=view.calculated_billionths,
        price_billionths=view.price_billionths,
        price_basis=view.price_basis,
        disputed_charge_billionths=view.disputed_charge_billionths,
    )


def _direction(choice: PresentedDirection) -> Direction:
    return Direction(Authority(choice.authority), choice.text)


def _present_direction(choice: DirectionView) -> PresentedDirection:
    return PresentedDirection(choice.authority, choice.text)


def _present(view: ArrangementView) -> Arrangement:
    brief = view.brief
    return Arrangement(
        arrangement_id=view.arrangement_id,
        revision=view.revision,
        structure=view.structure,
        genre=view.genre,
        prompt=view.prompt,
        placements=tuple(
            Placement(
                section=line.section,
                voice=line.voice,
                text=line.text,
                origin=line.origin,
                start=line.start,
                stop=line.stop,
                overlaps_with=line.overlaps_with,
            )
            for line in view.placements
        ),
        brief=Brief(
            structure=_present_direction(brief.structure),
            genre=_present_direction(brief.genre),
            prompt=_present_direction(brief.prompt),
            latitude=brief.latitude,
            refrain=brief.refrain,
        ),
    )


def _generator(view: GeneratorView) -> Generator:
    return Generator(view.provider, view.engine, view.model)


def _batch(view: ProductionObjectiveView) -> Batch:
    return Batch(
        view.approval.arrangement_id,
        view.approval.revision,
        _generator(view.generator),
        view.performances,
        view.automatic_review,
    )
