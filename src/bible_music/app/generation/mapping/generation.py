from typing import cast

from bible_music.domain.generation_progress import GenerationProgress
from bible_music.domain.generation_request import GenerationRequest
from bible_music.domain.production_run import Generation, ProductionRun, RequestPrice
from bible_music.domain.scripture import SongPassage

from ..views import (
    AllowanceView,
    GenerationOfferView,
    GenerationProgressView,
    RequestPreviewView,
)


def request_preview(
    request: GenerationRequest, performances: int
) -> RequestPreviewView:
    return RequestPreviewView(
        request.approval.arrangement_id,
        request.approval.revision,
        request.generator.provider,
        request.generator.engine,
        request.generator.model,
        performances,
        request.settings,
        request.prompt,
        request.lyrics,
    )


def generation_offer(
    run: ProductionRun | None,
    song: SongPassage,
    performances: int,
    price: RequestPrice | None,
    operations: tuple[GenerationProgress, ...],
    unavailable: str = "",
    preview: RequestPreviewView | None = None,
    confirmation: str | None = None,
) -> GenerationOfferView:
    allowance = None
    if run is not None:
        allowance = AllowanceView(
            run.limits.attempts_per_song,
            run.remaining_attempts(song),
            run.limits.budget_mills,
            run.settled_mills,
            run.reserved_mills,
            run.available_mills,
            run.calculated_mills,
            run.overrun_mills,
        )
    return GenerationOfferView(
        performances,
        price.mills if price else None,
        allowance,
        tuple(map(generation_progress, operations)),
        unavailable,
        preview,
        confirmation,
        price.basis.value if price else "",
    )


def generation_progress(
    progress: GenerationProgress, failures: tuple[str, ...] = ()
) -> GenerationProgressView:
    operation = progress.operation
    reservation = operation.reservation
    evidence = operation.evidence
    approval = progress.request.approval
    recordings = progress.recordings or ()
    return GenerationProgressView(
        progress.run_id,
        reservation.operation_id,
        approval.arrangement_id,
        approval.revision,
        cast(Generation, reservation.work).choices,
        evidence.status.name,
        operation.held_mills,
        evidence.charge_mills,
        progress.recordings is None and progress.needs_report,
        progress.pending,
        tuple(r.take_id for r in recordings if r.take_id),
        tuple(r.unavailable for r in recordings if r.unavailable) + failures,
        progress.outstanding,
        operation.calculated_mills,
        reservation.price.mills,
        reservation.price.basis.value,
    )
