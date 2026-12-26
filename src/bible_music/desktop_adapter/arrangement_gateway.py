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
    GenerateTakesCommand,
    ResumeGenerationCommand,
)
from bible_music.app.generation.errors import GenerationFailed, GenerationRejected
from bible_music.app.generation.ports.inbound import (
    GenerateTakesPort,
    InspectGenerationPort,
    ResumeGenerationPort,
)
from bible_music.app.generation.queries import InspectGenerationQuery
from bible_music.app.generation.views import (
    GenerationProgressView,
    OfferKind,
    RequestPreviewView,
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
from bible_music.domain.scripture import SongPassage
from bible_music.domain.usd import USD

from .arrangement_presenter import (
    Allowance,
    Arrangement,
    Brief,
    GenerationConsent,
    GenerationInspection,
    GenerationResult,
    Offer,
    Placement,
)
from .arrangement_presenter import Direction as PresentedDirection
from .background import BackgroundGateway


class QtArrangementGateway(BackgroundGateway):
    def __init__(
        self,
        preview: PreviewArrangementPort,
        approve: ApproveArrangementPort,
        latest: LatestArrangementPort,
        inspect_generation: InspectGenerationPort,
        generate: GenerateTakesPort,
        resume: ResumeGenerationPort,
    ) -> None:
        super().__init__(
            (
                ValueError,
                ArrangementStorageError,
                ProductionRunStorageError,
                PreferenceError,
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
            view = inspection.offer
            saved = view.allowance
            offer = Offer(
                view.kind.value,
                view.performances,
                view.price_billionths,
                Allowance(
                    saved.attempts_per_song,
                    saved.remaining,
                    saved.budget_billionths,
                    saved.settled_billionths,
                    saved.reserved_billionths,
                    saved.available_billionths,
                    saved.calculated_billionths,
                    saved.overrun_billionths,
                )
                if saved
                else None,
                None if view.eligible else view.refusal or "Generation unavailable.",
                _preview_text(view.preview, view.performances, view.kind)
                if view.preview
                else "",
                view.confirmation,
                view.price_basis,
            )
            return GenerationInspection(
                offer,
                tuple(
                    _operation(entry.progress, entry.can_resume)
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
            revision,
            song,
            consent.attempts_per_song,
            uuid4().hex,
            USD(consent.budget_billionths),
            consent.confirmation,
        )

        self._perform(lambda: _operation(self._generate(command)), saved, failed)

    def resume(
        self,
        run_id: str,
        operation_id: str,
        saved: Callable[[GenerationResult], None],
        failed: Callable[[str], None],
    ) -> None:
        command = ResumeGenerationCommand(run_id, operation_id)
        self._perform(lambda: _operation(self._resume(command)), saved, failed)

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


def _preview_text(view: RequestPreviewView, performances: int, kind: OfferKind) -> str:
    notice = (
        "Offline preview only."
        if kind is OfferKind.INSPECTION_ONLY
        else "Review before authorizing."
    )
    noun = "performance" if performances == 1 else "performances"
    prompt = f"Prompt\n{view.prompt}\n\n" if view.prompt is not None else ""
    return (
        f"Approved arrangement · {view.arrangement_id} · revision {view.revision}\n"
        f"{view.provider} · {view.engine} · {view.model + ' · ' if view.model else ''}"
        f"{performances} {noun}\n{view.settings}\n"
        f"{notice} Nothing submitted or reserved.\n\n"
        f"{prompt}Lyrics\n{view.lyrics}"
    )


def _operation(
    view: GenerationProgressView, can_resume: bool = False
) -> GenerationResult:
    return GenerationResult(
        view.run_id,
        view.operation_id,
        view.arrangement_id,
        view.revision,
        view.performances,
        view.status,
        view.held_billionths,
        view.charge_billionths,
        view.awaiting_results,
        len(view.pending),
        view.take_ids,
        view.failures,
        view.outstanding,
        view.calculated_billionths,
        view.price_billionths,
        view.price_basis,
        view.disputed_charge_billionths,
        can_resume,
    )


def _direction(choice: PresentedDirection) -> Direction:
    return Direction(Authority(choice.authority), choice.text)


def _present_direction(choice: DirectionView) -> PresentedDirection:
    return PresentedDirection(choice.authority, choice.text)


def _present(view: ArrangementView) -> Arrangement:
    brief = view.brief
    return Arrangement(
        view.arrangement_id,
        view.revision,
        view.structure,
        view.genre,
        view.prompt,
        tuple(
            Placement(
                line.section,
                line.voice,
                line.text,
                line.origin,
                line.start,
                line.stop,
                line.overlaps_with,
            )
            for line in view.placements
        ),
        Brief(
            _present_direction(brief.structure),
            _present_direction(brief.genre),
            _present_direction(brief.prompt),
            brief.latitude,
            brief.refrain,
        ),
    )
