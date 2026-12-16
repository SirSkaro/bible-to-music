"""Presentation policy for directing and inspecting one song passage."""

from collections.abc import Callable
from copy import replace
from dataclasses import dataclass
from typing import NamedTuple, Optional, Protocol

from reactivex import Observable, operators
from reactivex.subject import BehaviorSubject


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


class _State[Song](NamedTuple):
    song: Optional[Song] = None
    busy: bool = False
    description: str = ""
    directions: Directions = Directions()
    proposal_id: str = ""
    closing: bool = False

    def working(self) -> "_State[Song]":
        return _State(self.song, busy=True, directions=self.directions)

    def view(self) -> ArrangementVm:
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
        )


class ArrangementPresenter[Song]:
    """The song reference travels unchanged between the selection and the gateway."""

    def __init__(self, gateway: ArrangementGateway[Song]) -> None:
        self._gateway = gateway
        self._state = BehaviorSubject(_State[Song]())
        self._vm = self._state.pipe(operators.map(_State.view))

    @property
    def vm(self) -> Observable[ArrangementVm]:
        return self._vm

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
        self._state.on_next(
            replace(
                self._state.value,
                busy=False,
                description=_describe("Approved", approval),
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
        state = replace(self._state.value, busy=False)
        if approval:
            state = replace(
                state,
                directions=Directions.restore(approval),
                description=_describe("Approved", approval),
            )
        self._state.on_next(state)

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
