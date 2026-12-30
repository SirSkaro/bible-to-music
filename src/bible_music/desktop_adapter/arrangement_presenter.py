"""Presentation policy for directing and inspecting one song passage."""

from collections.abc import Callable
from copy import replace
from dataclasses import dataclass
from typing import NamedTuple, Optional, Protocol, cast

from reactivex import Observable, operators
from reactivex.subject import BehaviorSubject, Subject

from .generation_presenter import (
    GenerationConsent,
    GenerationInspection,
    GenerationResult,
    GenerationState,
    GenerationVm,
)
from .objective_presenter import (
    Batch,
    BatchOffer,
    DelegationConsent,
    ObjectiveInspection,
    ObjectiveState,
    ObjectiveVm,
)


class Direction(NamedTuple):
    authority: str
    text: str = ""


class Brief(NamedTuple):
    structure: Direction
    genre: Direction
    prompt: Direction
    latitude: str
    refrain: str


class Placement(NamedTuple):
    section: str
    voice: str
    text: str
    origin: str
    start: Optional[int]
    stop: Optional[int]
    overlaps_with: Optional[int] = None


class Arrangement(NamedTuple):
    arrangement_id: str
    revision: str
    structure: str
    genre: str
    prompt: str
    placements: tuple[Placement, ...]
    brief: Brief


class ArrangementGateway[Song](Protocol):
    def inspect_objective(
        self,
        song: Song,
        loaded: Callable[[ObjectiveInspection], None],
        failed: Callable[[str], None],
    ) -> None: ...

    def save_objective(
        self,
        song: Song,
        draft: Batch,
        saved: Callable[[ObjectiveInspection], None],
        failed: Callable[[str], None],
    ) -> None: ...

    def intervene(
        self,
        song: Song,
        objective_id: str,
        action: str,
        saved: Callable[[BatchOffer], None],
        failed: Callable[[str], None],
    ) -> None: ...

    def delegate_batch(
        self,
        song: Song,
        consent: DelegationConsent,
        saved: Callable[[GenerationResult], None],
        failed: Callable[[str], None],
    ) -> None: ...

    def commission_next(
        self,
        song: Song,
        objective_id: str,
        saved: Callable[[GenerationResult], None],
        failed: Callable[[str], None],
    ) -> None: ...

    def inspect_generation(
        self,
        song: Song,
        approval: Arrangement,
        loaded: Callable[[GenerationInspection], None],
        failed: Callable[[str], None],
    ) -> None: ...

    def generate(
        self,
        song: Song,
        approval: Arrangement,
        consent: GenerationConsent,
        saved: Callable[[GenerationResult], None],
        failed: Callable[[str], None],
    ) -> None: ...

    def resume(
        self,
        run_id: str,
        operation_id: str,
        saved: Callable[[GenerationResult], None],
        failed: Callable[[str], None],
    ) -> None: ...

    def latest(
        self,
        song: Song,
        loaded: Callable[[Optional[Arrangement]], None],
        failed: Callable[[str], None],
    ) -> None: ...

    def preview(
        self,
        song: Song,
        brief: Brief,
        proposed: Callable[[Arrangement], None],
        failed: Callable[[str], None],
    ) -> None: ...

    def approve(
        self,
        song: Song,
        arrangement_id: str,
        saved: Callable[[Arrangement], None],
        failed: Callable[[str], None],
    ) -> None: ...


@dataclass(frozen=True)
class Directions:
    structure_authority: str = "Delegated"
    fixed_structure: str = "Verse only"
    guidance: str = ""
    genre_authority: str = "Delegated"
    genre: str = ""
    prompt_authority: str = "Delegated"
    prompt: str = ""
    latitude: str = "Balanced"
    refrain: str = ""

    def brief(self) -> Brief:
        match self.structure_authority:
            case "Fixed":
                structure = self.fixed_structure
            case "Guided":
                structure = self.guidance
            case _:
                structure = ""
        return Brief(
            Direction(self.structure_authority, structure),
            _direction(self.genre_authority, self.genre),
            _direction(self.prompt_authority, self.prompt),
            self.latitude,
            self.refrain,
        )

    @classmethod
    def restore(cls, approved: Arrangement) -> "Directions":
        brief = approved.brief
        fixed, guidance = cls.fixed_structure, ""
        match brief.structure.authority:
            case "Fixed":
                fixed = approved.structure
            case "Guided":
                guidance = brief.structure.text
        return cls(
            structure_authority=brief.structure.authority,
            fixed_structure=fixed,
            guidance=guidance,
            genre_authority=brief.genre.authority,
            genre=brief.genre.text,
            prompt_authority=brief.prompt.authority,
            prompt=brief.prompt.text,
            latitude=brief.latitude,
            refrain=brief.refrain,
        )


@dataclass(frozen=True)
class ArrangementVm:
    directions: Directions
    description: str
    preview_enabled: bool
    approve_enabled: bool
    structure_enabled: bool
    genre_enabled: bool
    prompt_enabled: bool
    busy: bool
    closed: bool
    generation: GenerationVm
    objective_available: bool
    objective: Optional[ObjectiveVm]


class _State[Song](NamedTuple):
    song: Optional[Song] = None
    busy: bool = False
    description: str = ""
    directions: Directions = Directions()
    proposal_id: str = ""
    closing: bool = False
    approval: Optional[Arrangement] = None
    generation: GenerationState = GenerationState()
    objective: Optional[ObjectiveState] = None

    def working(self) -> "_State[Song]":
        return _State(self.song, busy=True, directions=self.directions)

    def generating(self, status: str) -> "_State[Song]":
        return replace(
            self, busy=True, generation=replace(self.generation, status=status)
        )

    def view(self) -> ArrangementVm:
        return ArrangementVm(
            directions=self.directions,
            description=self.description,
            preview_enabled=self.song is not None and not self.busy,
            approve_enabled=bool(self.proposal_id),
            structure_enabled=_editable(self.directions.structure_authority),
            genre_enabled=_editable(self.directions.genre_authority),
            prompt_enabled=_editable(self.directions.prompt_authority),
            busy=self.busy,
            closed=self.closing and not self.busy,
            generation=self.generation.view(busy=self.busy),
            objective_available=self.approval is not None,
            objective=self.objective.view(self.generation.allowance())
            if self.objective
            else None,
        )


class ArrangementPresenter[Song]:
    """The song reference travels unchanged between the selection and the gateway."""

    def __init__(self, gateway: ArrangementGateway[Song]) -> None:
        self._gateway = gateway
        self._changes: dict[tuple[str, str], GenerationResult] = {}
        self._recorded = Subject[tuple[str, ...]]()
        self._state = BehaviorSubject(_State[Song]())
        self._vm = self._state.pipe(operators.map(_State.view))

    @property
    def vm(self) -> Observable[ArrangementVm]:
        return self._vm

    @property
    def recorded(self) -> Observable[tuple[str, ...]]:
        return self._recorded

    def open_song(self, song: Song) -> bool:
        if self._state.value.busy:
            return False
        self._state.on_next(_State(song, busy=True))
        self._gateway.latest(song, self._loaded, self._failed)
        return True

    def request_close(self) -> bool:
        state = self._state.value
        if state.busy:
            self._state.on_next(replace(state, closing=True))
            return False
        return True

    def edit(self, directions: Directions) -> None:
        state = self._state.value
        if not state.busy:
            self._state.on_next(_State(state.song, directions=directions))

    def preview(self) -> None:
        state = self._state.value
        if state.song is None or state.busy:
            return
        self._state.on_next(state.working())
        self._gateway.preview(
            state.song, state.directions.brief(), self._proposed, self._failed
        )

    def approve(self) -> None:
        state = self._state.value
        if state.song is None or not state.proposal_id:
            return
        self._state.on_next(state.working())
        self._gateway.approve(state.song, state.proposal_id, self._saved, self._failed)

    def _saved(self, approval: Arrangement) -> None:
        state = replace(
            self._state.value,
            approval=approval,
            description=_describe("Approved", approval),
        )
        self._refresh_generation(state)

    def _change_generation(self, generation: GenerationState) -> None:
        state = self._state.value
        if not state.busy and generation is not state.generation:
            self._state.on_next(replace(state, generation=generation))

    def open_objective(self) -> None:
        state = self._state.value
        if state.busy or state.approval is None or state.song is None:
            return
        self._state.on_next(
            replace(
                state,
                busy=True,
                objective=ObjectiveState(),
                generation=state.generation.inspect_request(False),
            )
        )
        approval = state.approval
        self._gateway.inspect_objective(
            state.song,
            lambda inspection: self._objective_done(
                ObjectiveState.opened(
                    approval.arrangement_id, approval.revision, inspection
                )
            ),
            lambda reason: self._objective_done(ObjectiveState(error=reason)),
        )

    def edit_objective(self, count: int, automatic_review: bool) -> None:
        state = self._state.value
        objective = state.objective
        if not state.busy and objective and objective.draft:
            draft = replace(
                objective.draft, count=count, automatic_review=automatic_review
            )
            self._state.on_next(
                replace(state, objective=replace(objective, draft=draft, error=""))
            )

    def save_objective(self) -> None:
        state = self._state.value
        objective = state.objective
        if state.busy or state.song is None or not objective or not objective.can_save:
            return
        self._state.on_next(replace(state, busy=True))
        self._gateway.save_objective(
            state.song,
            cast(Batch, objective.draft),
            lambda saved: self._objective_done(
                ObjectiveState(saved.saved, saved.saved, batch=saved.batch)
            ),
            lambda reason: self._objective_done(replace(objective, error=reason)),
        )

    def _objective_done(self, objective: ObjectiveState) -> None:
        state = replace(self._state.value, objective=objective)
        if self._changes and not state.closing:
            self._refresh_generation(state)
        else:
            self._state.on_next(replace(state, busy=False))

    def intervene(self, action: str) -> None:
        state = self._state.value
        objective = state.objective
        if state.busy or state.song is None or not objective or not objective.batch:
            return
        batch = objective.batch
        if action not in batch.interventions:
            return
        self._state.on_next(replace(state, busy=True))
        self._gateway.intervene(
            state.song,
            batch.objective_id,
            action,
            lambda updated: self._objective_done(
                replace(objective, batch=updated, error="")
            ),
            lambda reason: self._objective_done(ObjectiveState(error=reason)),
        )

    def commission(self) -> None:
        state = self._state.value
        if state.busy or state.objective is None or state.song is None:
            return
        proposed = state.generation.allowance()
        batch = state.objective.permitted(proposed)
        if batch is None:
            return
        self._state.on_next(
            replace(
                state,
                busy=True,
                objective=replace(state.objective, error="Commissioning…"),
            )
        )
        if batch.delegated:
            self._gateway.commission_next(
                state.song, batch.objective_id, self._generated, self._generation_done
            )
            return
        allowance = batch.offer.allowance or proposed
        consent = DelegationConsent(
            batch.objective_id,
            allowance.limit,
            allowance.budget_billionths,
            cast(str, batch.offer.confirmation),
        )
        self._gateway.delegate_batch(
            state.song, consent, self._generated, self._generation_done
        )

    def set_automatic_review(self, enabled: bool) -> None:
        self._change_generation(
            replace(self._state.value.generation, automatic_review=enabled)
        )

    def set_attempts(self, attempts: int) -> None:
        self._change_generation(self._state.value.generation.set_attempts(attempts))

    def set_cap_cents(self, cap: int) -> None:
        self._change_generation(self._state.value.generation.set_cap_cents(cap))

    def inspect_request(self, inspecting: bool) -> None:
        state = self._state.value
        if not state.busy:
            self._state.on_next(
                replace(
                    state,
                    objective=None,
                    generation=state.generation.inspect_request(inspecting),
                )
            )

    def select_operation(self, index: int) -> None:
        self._change_generation(self._state.value.generation.select(index))

    def generate(self) -> None:
        state = self._state.value
        if state.busy or state.approval is None or state.song is None:
            return
        consent = state.generation.consent()
        if consent is None:
            return
        self._state.on_next(
            replace(
                state, generation=replace(state.generation, automatic_review=False)
            ).generating("Generating…")
        )
        self._gateway.generate(
            state.song,
            state.approval,
            consent,
            self._generated,
            self._generation_done,
        )

    def resume(self) -> None:
        state = self._state.value
        operation = state.generation.recovery
        if state.busy or operation is None:
            return
        self._state.on_next(state.generating("Resuming…"))
        self._gateway.resume(
            operation.run_id,
            operation.operation_id,
            self._generated,
            self._generation_done,
        )

    def recovered(self, result: GenerationResult) -> None:
        """Refresh a displayed request without reopening the creative brief."""
        if result.take_ids:
            self._recorded.on_next(result.take_ids)
        state = self._state.value
        if state.approval is None or state.closing:
            return
        key = result.run_id, result.operation_id
        if state.busy:
            self._changes[key] = result
        elif any(
            (entry.result.run_id, entry.result.operation_id) == key
            and entry.result != result
            for entry in state.generation.operations
        ):
            self._changes[key] = result
            self._refresh_generation(replace(state, busy=True))

    def _generated(self, result: GenerationResult) -> None:
        if result.take_ids:
            self._recorded.on_next(result.take_ids)
        self._generation_done(result.outcome)

    def _generation_done(self, status: str) -> None:
        state = self._state.value
        if state.objective:
            state = replace(state, objective=replace(state.objective, error=status))
        self._refresh_generation(state.generating(status))

    def _refresh_generation(self, state: _State[Song]) -> None:
        self._state.on_next(state)
        changes, self._changes = self._changes, {}
        # Only an approval or a generation result can trigger this lookup.
        self._gateway.inspect_generation(
            cast(Song, state.song),
            cast(Arrangement, state.approval),
            lambda inspection: self._inspected(inspection, changes),
            self._inspection_failed,
        )

    def _inspected(
        self,
        inspection: GenerationInspection,
        changes: dict[tuple[str, str], GenerationResult],
    ) -> None:
        state = self._state.value
        if self._changes and not state.closing:
            self._changes = changes | self._changes
            self._refresh_generation(state)
            return
        generation = state.generation.inspected(inspection)
        if changes:
            generation = generation.refreshed(state.generation, changes)
        if state.objective and state.objective.batch and not state.closing:
            objective = state.objective
            self._state.on_next(replace(state, generation=generation))
            self._gateway.inspect_objective(
                cast(Song, state.song),
                lambda inspection: self._objective_done(
                    replace(objective, saved=inspection.saved, batch=inspection.batch)
                ),
                lambda reason: self._objective_done(ObjectiveState(error=reason)),
            )
            return
        self._state.on_next(replace(state, busy=False, generation=generation))

    def _inspection_failed(self, reason: str) -> None:
        state = self._state.value
        if state.objective:
            state = replace(state, objective=ObjectiveState(error=reason))
        self._state.on_next(
            replace(
                state, busy=False, generation=state.generation.inspection_failed(reason)
            )
        )

    def _proposed(self, proposal: Arrangement) -> None:
        self._state.on_next(
            replace(
                self._state.value,
                busy=False,
                description=_describe("Proposed", proposal),
                proposal_id=proposal.arrangement_id,
            )
        )

    def _loaded(self, approval: Optional[Arrangement]) -> None:
        if approval:
            self._refresh_generation(
                replace(
                    self._state.value,
                    approval=approval,
                    directions=Directions.restore(approval),
                    description=_describe("Approved", approval),
                )
            )
        else:
            self._state.on_next(replace(self._state.value, busy=False))

    def _failed(self, message: str) -> None:
        self._state.on_next(replace(self._state.value, busy=False, description=message))


def _editable(authority: str) -> bool:
    return authority in ("Fixed", "Guided")


def _direction(authority: str, text: str) -> Direction:
    return Direction(authority, text if _editable(authority) else "")


def _describe(state: str, arrangement: Arrangement) -> str:
    lines = [
        f"{state} arrangement · {arrangement.arrangement_id} · revision {arrangement.revision}",
        f"Structure · {arrangement.structure}",
        f"Genre · {arrangement.genre}",
        f"Prompt · {arrangement.prompt}",
    ]
    for number, line in enumerate(arrangement.placements, start=1):
        origin = line.origin
        if line.start is not None:
            first = line.start + 1
            span = (
                f"word {first}" if first == line.stop else f"words {first}–{line.stop}"
            )
            origin += f" · {span}"
        if line.overlaps_with is not None:
            origin += f" · overlaps {line.overlaps_with + 1}"
        lines.append(f"\n{number}. {line.section} · {line.voice} · {origin}")
        lines.append(line.text)
    return "\n".join(lines)
