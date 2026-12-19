from typing import cast

from bible_music.domain.generation_progress import GenerationProgress
from bible_music.domain.generation_request import GenerationRequest
from bible_music.domain.production_run import Generation, ProductionRun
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
    maximum_cents: int,
    operations: tuple[GenerationProgress, ...],
    unavailable: str = "",
    preview: RequestPreviewView | None = None,
) -> GenerationOfferView:
    if run is None:
        return GenerationOfferView(
            performances,
            maximum_cents,
            0,
            None,
            unavailable=unavailable,
            preview=preview,
        )
    limit = run.limits.attempts_per_song
    usage = run.attempts.get(song)
    allowance = AllowanceView(limit, usage.remaining if usage else limit)
    return GenerationOfferView(
        performances,
        maximum_cents,
        run.available_cents,
        allowance,
        tuple(map(generation_progress, operations)),
        unavailable,
        preview,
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
        operation.held_cents,
        evidence.charge_cents,
        progress.recordings is None and progress.needs_report,
        progress.pending,
        tuple(r.take_id for r in recordings if r.take_id),
        tuple(r.unavailable for r in recordings if r.unavailable) + failures,
        progress.outstanding,
    )
