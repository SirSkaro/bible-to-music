"""Presentation policy for the producer's editable passage plan."""

from collections.abc import Callable
from copy import replace
from enum import StrEnum
from typing import NamedTuple, Protocol

from reactivex import Observable, operators
from reactivex.subject import BehaviorSubject, Subject


class Ending(StrEnum):
    SENTENCE = "Sentence endings"
    SENTENCE_OR_SEMICOLON = "Sentence endings or semicolons"
    ANY_WORD = "Any whole word"


class Source(NamedTuple):
    translation: str = ""
    reference: str = ""
    text: str = ""
    ending: Ending = Ending.SENTENCE
    require_verse_end: bool = False


class PassageChoices(NamedTuple):
    source: Source
    pins: frozenset[int] = frozenset()
    cuts: frozenset[int] = frozenset()
    source_stop: int | None = None


class Boundary(NamedTuple):
    position: int
    label: str


class PassagePreview(NamedTuple):
    description: str
    boundaries: tuple[Boundary, ...]
    cuts: frozenset[int] = frozenset()
    valid: bool = False
    endpoints: tuple[Boundary, ...] = ()
    needs_selection: bool = False
    endpoint_prompt: str = "Use the whole pasted range"


class PassageGateway[Saved](Protocol):
    def preview(
        self,
        choices: PassageChoices,
        show: Callable[[PassagePreview], None],
        failed: Callable[[str], None],
    ) -> None: ...

    def propose(
        self,
        choices: PassageChoices,
        show: Callable[[PassagePreview], None],
        failed: Callable[[str], None],
    ) -> None: ...

    def save(
        self,
        choices: PassageChoices,
        saved: Callable[[Saved], None],
        failed: Callable[[str], None],
    ) -> None: ...


class BoundaryRow(NamedTuple):
    position: int
    label: str
    pinned: bool
    proposed: bool


class PassageVm(NamedTuple):
    description: str
    boundaries: tuple[BoundaryRow, ...]
    save_enabled: bool
    busy: bool
    endpoints: tuple[Boundary, ...]
    endpoint_prompt: str
    source_stop: int | None
    cuts_enabled: bool
    closed: bool


class _State(NamedTuple):
    choices: PassageChoices = PassageChoices(Source())
    description: str = ""
    preview: PassagePreview = PassagePreview("", ())
    valid: bool = False
    busy: bool = False
    closing: bool = False

    def view(self) -> PassageVm:
        rows = tuple(self._row(option) for option in self.preview.boundaries)
        return PassageVm(
            self.description,
            rows,
            self.valid and not self.busy,
            self.busy,
            self.preview.endpoints,
            self.preview.endpoint_prompt,
            self.choices.source_stop,
            not self.preview.needs_selection,
            self.closing and not self.busy,
        )

    def _row(self, option: Boundary) -> BoundaryRow:
        position, label = option
        pinned = position in self.choices.pins
        proposed = position in self.choices.cuts
        if pinned:
            label += " · Producer pinned"
        elif proposed:
            label += " · Artist proposed"
        return BoundaryRow(position, label, pinned, proposed)


class PassagePresenter[Saved]:
    def __init__(self, gateway: PassageGateway[Saved]) -> None:
        self._gateway = gateway
        self._saved = Subject[Saved]()
        self._state = BehaviorSubject(_State())
        self._vm = self._state.pipe(operators.map(_State.view))

    @property
    def vm(self) -> Observable[PassageVm]:
        return self._vm

    @property
    def saved(self) -> Observable[Saved]:
        return self._saved.pipe(operators.as_observable())

    def request_close(self) -> bool:
        state = self._state.value
        if state.busy:
            self._state.on_next(replace(state, closing=True))
            return False
        return True

    def save(self) -> None:
        state = self._state.value
        if not state.valid or state.busy:
            return
        self._state.on_next(replace(state, busy=True))
        self._gateway.save(state.choices, self._approved, self._failed)

    def _approved(self, saved: Saved) -> None:
        if self._state.value.closing:
            self._state.on_next(_State(closing=True))
        else:
            self._state.on_next(_State())
            self._saved.on_next(saved)

    def edit(self, source: Source) -> None:
        if self._state.value.busy:
            return
        choices = self._state.value.choices
        previous = choices.source
        if (source.reference, source.text) != (previous.reference, previous.text):
            self._state.on_next(_State(PassageChoices(source)))
        else:
            self._revise(replace(choices, source=source))

    def choose_endpoint(self, position: int | None) -> None:
        choices = replace(self._state.value.choices, source_stop=position)
        self._revise(choices)
        self.preview()

    def pin(self, position: int) -> None:
        choices = self._state.value.choices
        self._revise(
            replace(
                choices,
                pins=choices.pins.union({position}),
                cuts=choices.cuts.difference({position}),
            )
        )

    def remove(self, position: int) -> None:
        choices = self._state.value.choices
        self._revise(
            replace(
                choices,
                pins=choices.pins.difference({position}),
                cuts=choices.cuts.difference({position}),
            )
        )

    def _revise(self, choices: PassageChoices) -> None:
        if self._state.value.busy:
            return
        self._state.on_next(
            replace(
                self._state.value,
                choices=choices,
                valid=False,
                description="Preview the plan to apply these choices.",
            )
        )

    def preview(self) -> None:
        choices = self._state.value.choices
        if self._begin(choices, "Previewing the plan…"):
            self._gateway.preview(choices, self._show, self._failed)

    def propose(self) -> None:
        choices = replace(self._state.value.choices, cuts=frozenset())
        if self._begin(choices, "Asking the artist…"):
            self._gateway.propose(choices, self._show, self._failed)

    def _begin(self, choices: PassageChoices, description: str) -> bool:
        state = self._state.value
        if state.busy:
            return False
        if not choices.source.reference:
            self._failed("Enter a Scripture range.")
            return False
        self._state.on_next(
            replace(
                state, choices=choices, busy=True, valid=False, description=description
            )
        )
        return True

    def _show(self, preview: PassagePreview) -> None:
        choices = replace(self._state.value.choices, cuts=preview.cuts)
        self._state.on_next(
            _State(
                choices,
                preview.description,
                preview,
                preview.valid,
                closing=self._state.value.closing,
            )
        )

    def _failed(self, message: str) -> None:
        self._state.on_next(replace(self._state.value, busy=False, description=message))
