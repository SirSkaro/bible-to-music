from typing import cast

from bible_music.domain.generation_progress import GenerationProgress
from bible_music.domain.generation_request import GenerationRequest
from bible_music.domain.production_objective import BatchAuthority
from bible_music.domain.production_run import Generation, ProductionRun, RequestPrice
from bible_music.domain.scripture import SongPassage

from ..views import (
    AllowanceView,
    BatchAuthorityView,
    BatchInspectionView,
    GenerationHistoryEntryView,
    GenerationHistoryView,
    GenerationOfferView,
    GenerationProgressView,
    OfferKind,
    RequestPreviewView,
)


def request_preview(request: GenerationRequest) -> RequestPreviewView:
    return RequestPreviewView(
        request.approval.arrangement_id,
        request.approval.revision,
        request.generator.provider,
        request.generator.engine,
        request.generator.model,
        request.settings,
        request.prompt,
        request.lyrics,
    )


def generation_offer(
    run: ProductionRun | None,
    song: SongPassage,
    performances: int,
    price: RequestPrice | None,
    kind: OfferKind,
    refusal: str | None,
    preview: RequestPreviewView | None = None,
    confirmation: str | None = None,
) -> GenerationOfferView:
    allowance = None
    if run is not None:
        balance = run.balance
        allowance = AllowanceView(
            run.limits.attempts_per_song,
            run.remaining_attempts(song),
            balance.cap.billionths,
            balance.settled.billionths,
            balance.reserved.billionths,
            balance.available.billionths,
            balance.calculated.billionths,
            balance.overrun.billionths,
        )
    return GenerationOfferView(
        kind,
        performances,
        price.amount.billionths if price else None,
        allowance,
        refusal,
        preview,
        confirmation,
        price.basis.value if price else "",
    )


def generation_history(
    entries: tuple[tuple[GenerationProgress, bool], ...],
) -> GenerationHistoryView:
    return GenerationHistoryView(
        tuple(
            GenerationHistoryEntryView(generation_progress(progress), can_resume)
            for progress, can_resume in entries
        )
    )


def generation_progress(
    progress: GenerationProgress, failures: tuple[str, ...] = ()
) -> GenerationProgressView:
    operation = progress.operation
    reservation = operation.reservation
    evidence = operation.evidence
    disputed = operation.disputed_charge
    approval = progress.request.approval
    recordings = progress.recordings or ()
    return GenerationProgressView(
        progress.run_id,
        reservation.operation_id,
        approval.arrangement_id,
        approval.revision,
        cast(Generation, reservation.work).choices,
        evidence.status.name,
        operation.held.billionths,
        evidence.charge.billionths if evidence.charge is not None else None,
        progress.needs_report,
        progress.pending,
        tuple(r.take_id for r in recordings if r.take_id),
        (
            (progress.delivery_loss,)
            if progress.delivery_loss
            else tuple(r.unavailable for r in recordings if r.unavailable)
        )
        + failures,
        progress.outstanding,
        operation.calculated.billionths,
        reservation.price.amount.billionths,
        reservation.price.basis.value,
        disputed.billionths if disputed is not None else None,
    )


def batch_inspection(
    batch: BatchAuthority, offer: GenerationOfferView
) -> BatchInspectionView:
    return BatchInspectionView(batch_authority(batch), offer)


def batch_authority(batch: BatchAuthority) -> BatchAuthorityView:
    usage = batch.usage
    return BatchAuthorityView(
        batch.objective.objective_id,
        usage.used,
        usage.held,
        usage.remaining,
        batch.terms is not None,
        tuple(action.value for action in batch.interventions),
        batch.closed,
    )
