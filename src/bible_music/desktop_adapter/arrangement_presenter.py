"""Presentation policy for directing and inspecting one song passage."""

from collections.abc import Callable
from copy import replace
from dataclasses import dataclass
from typing import NamedTuple, Optional, Protocol, cast

from reactivex import Observable, operators
from reactivex.subject import BehaviorSubject, Subject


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


class Allowance(NamedTuple):
    limit: int
    remaining: int


class GenerationResult(NamedTuple):
    run_id: str
    operation_id: str
    arrangement_id: str
    revision: str
    performances: int
    status: str
    held_cents: int
    charge_cents: Optional[int]
    awaiting_results: bool
    pending: int
    take_ids: tuple[str, ...]
    failures: tuple[str, ...]
    outstanding: bool

    @property
    def description(self) -> str:
        approval = f"Arrangement {self.arrangement_id} · revision {self.revision}"
        return f"{approval} · {self._billing()} · {self._recordings()}"

    def _billing(self) -> str:
        if self.status == "REJECTED":
            return "Rejected · reservation released"
        if self.charge_cents is not None:
            return f"${self.charge_cents / 100:.2f} settled"
        reason = (
            "Charge unconfirmed" if self.status == "ACCEPTED" else "Acceptance unknown"
        )
        return f"{reason} · ${self.held_cents / 100:.2f} reserved"

    def _recordings(self) -> str:
        if self.awaiting_results:
            return "Awaiting results"
        unit = "recording" if self.performances == 1 else "recordings"
        summary = f"{len(self.take_ids)} of {self.performances} {unit} saved"
        if self.pending:
            noun = "recording" if self.pending == 1 else "recordings"
            summary += f" · {self.pending} {noun} to retrieve"
        return " ".join((summary, *self.failures))

    def describe(self) -> str:
        count = self.performances
        saved = len(self.take_ids)
        if saved:
            noun = "take" if saved == 1 else "takes"
            status = f"Saved {noun} {', '.join(self.take_ids)}"
            if saved < count:
                status += f" · {saved} of {count} recordings available"
        elif self.status == "REJECTED":
            status = "Generation rejected · reservation released"
        elif self.outstanding:
            status = "Generation pending"
        else:
            unit = "attempt" if count == 1 else "attempts"
            status = f"No usable recordings · {count} {unit} used"
        return " ".join((status, *self.failures))


class Offer(NamedTuple):
    performances: int
    maximum_cents: int
    available_cents: int
    allowance: Optional[Allowance]
    operations: tuple[GenerationResult, ...] = ()
    unavailable: str = ""
    request_preview: str = ""

    def action(self) -> str:
        verb = "Start run and generate" if self.allowance is None else "Generate"
        noun = "take" if self.performances == 1 else "takes"
        return f"{verb} {noun}"

    def describe(self, remaining: int) -> str:
        noun = "performance" if self.performances == 1 else "performances"
        unit = "attempt" if remaining == 1 else "attempts"
        if self.unavailable:
            return f"{self.unavailable} · {remaining} {unit} remaining"
        return (
            f"{self.performances} spoken {noun} · ${self.maximum_cents / 100:.2f} maximum"
            f" · ${self.available_cents / 100:.2f} available · {remaining} {unit} remaining"
        )


class ArrangementGateway[Song](Protocol):
    def offer(
        self,
        song: Song,
        approval: Arrangement,
        loaded: Callable[[Offer], None],
        failed: Callable[[str], None],
    ) -> None: ...

    def generate(
        self,
        song: Song,
        approval: Arrangement,
        attempts: int,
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
    offer: str
    attempts: int
    attempts_editable: bool
    generate_label: str
    generate_enabled: bool
    generation_status: str
    operations: tuple[GenerationResult, ...]
    request_preview: str
    speech_available: bool


class _State[Song](NamedTuple):
    song: Optional[Song] = None
    busy: bool = False
    description: str = ""
    directions: Directions = Directions()
    proposal_id: str = ""
    closing: bool = False
    approval: Optional[Arrangement] = None
    offer: Optional[Offer] = None
    attempts: int = 3
    generation_status: str = ""

    def working(self) -> "_State[Song]":
        return _State(self.song, busy=True, directions=self.directions)

    def view(self) -> ArrangementVm:
        allowance = self.offer.allowance if self.offer else None
        limit = allowance.limit if allowance else self.attempts
        remaining = allowance.remaining if allowance else limit
        return ArrangementVm(
            self.directions,
            self.description,
            self.song is not None and not self.busy,
            bool(self.proposal_id),
            _editable(self.directions.structure_authority),
            _editable(self.directions.genre_authority),
            _editable(self.directions.prompt_authority),
            self.busy,
            self.closing and not self.busy,
            self.offer.describe(remaining) if self.offer else "",
            limit,
            bool(self.offer) and allowance is None,
            self.offer.action() if self.offer else "",
            self.offer is not None
            and not self.busy
            and not self.offer.unavailable
            and remaining >= self.offer.performances,
            self.generation_status,
            self.offer.operations if self.offer else (),
            self.offer.request_preview if self.offer else "",
            self.offer is not None and not self.offer.unavailable,
        )


class ArrangementPresenter[Song]:
    """The song reference travels unchanged between the selection and the gateway."""

    def __init__(self, gateway: ArrangementGateway[Song]) -> None:
        self._gateway = gateway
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
        self._refresh_offer(state)

    def set_attempts(self, attempts: int) -> None:
        state = self._state.value
        if state.view().attempts_editable and not state.busy:
            self._state.on_next(replace(state, attempts=attempts))

    def generate(self) -> None:
        state = self._state.value
        view = state.view()
        if not view.generate_enabled or state.approval is None or state.song is None:
            return
        self._state.on_next(replace(state, busy=True, generation_status="Generating…"))
        self._gateway.generate(
            state.song,
            state.approval,
            view.attempts,
            self._generated,
            self._generation_done,
        )

    def resume(self, index: int) -> None:
        state = self._state.value
        operations = state.view().operations
        if state.busy or not 0 <= index < len(operations):
            return
        operation = operations[index]
        if not operation.outstanding:
            return
        self._state.on_next(replace(state, busy=True, generation_status="Resuming…"))
        self._gateway.resume(
            operation.run_id,
            operation.operation_id,
            self._generated,
            self._generation_done,
        )

    def _generated(self, result: GenerationResult) -> None:
        if result.take_ids:
            self._recorded.on_next(result.take_ids)
        self._generation_done(result.describe())

    def _generation_done(self, status: str) -> None:
        self._refresh_offer(replace(self._state.value, generation_status=status))

    def _refresh_offer(self, state: _State[Song]) -> None:
        self._state.on_next(state)
        # Only an approval or a generation result can trigger this lookup.
        self._gateway.offer(
            cast(Song, state.song),
            cast(Arrangement, state.approval),
            self._offered,
            self._offer_failed,
        )

    def _offered(self, offer: Offer) -> None:
        self._state.on_next(replace(self._state.value, busy=False, offer=offer))

    def _offer_failed(self, reason: str) -> None:
        state = self._state.value
        message = f"{state.generation_status} {reason}".strip()
        self._state.on_next(
            replace(state, busy=False, offer=None, generation_status=message)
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
            self._refresh_offer(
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
