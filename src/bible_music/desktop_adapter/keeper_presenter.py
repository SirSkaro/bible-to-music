"""Presentation policy for producer rubric reviews and keeper selection."""

from collections.abc import Callable
from dataclasses import dataclass, replace
from functools import partial
from typing import Optional, Protocol

from .take_review_gateway_contract import (
    AudioLoad,
    AudioPlayback,
    AudioRevisionReference,
    AuditionAudio,
    Finalist,
    FinalistComparison,
    Finalists,
    KeeperGateway,
    KeeperSelection,
    RegisteredTake,
    Rubric,
    RubricJudgment,
    SavedKeeper,
)


@dataclass(frozen=True)
class KeeperContext:
    take: Optional[RegisteredTake]
    audio: Optional[AuditionAudio]
    blind_review_id: Optional[str]
    has_repair_joins: bool
    idle: bool
    can_act_on_take: bool


@dataclass(frozen=True)
class KeeperPaneVm:
    available: bool
    audio_reference: Optional[tuple[str, str]]
    can_compare: bool
    can_review: bool
    can_cite_blind_review: bool
    has_repair_joins: bool
    rubrics: tuple[Rubric, ...]
    finalist_rubric: str
    finalist_labels: tuple[str, ...]
    finalist_index: Optional[int]
    finalist_evidence: str
    can_act_on_finalist: bool
    keeper_label: str
    can_act_on_keeper: bool


class RunKeeperOperation(Protocol):
    def __call__[Result](
        self,
        status: str,
        operation: Callable[[Callable[[Result], None], Callable[[str], None]], None],
        apply: Callable[[Result], str],
    ) -> None: ...


@dataclass(frozen=True)
class _State:
    rubrics: tuple[Rubric, ...] = ()
    finalists: Optional[Finalists] = None
    finalist_heading: str = "Comparison"
    finalist_index: Optional[int] = None
    keeper: Optional[Finalist] = None

    @property
    def selected_finalist(self) -> Optional[Finalist]:
        if self.finalists is None or self.finalist_index is None:
            return None
        return self.finalists.entries[self.finalist_index]


class KeeperPresenter:
    def __init__(
        self,
        gateway: KeeperGateway,
        playback: AudioPlayback,
        context: Callable[[], KeeperContext],
        perform: RunKeeperOperation,
        refresh_view: Callable[[], None],
    ) -> None:
        self._gateway = gateway
        self._playback = playback
        self._context = context
        self._perform = perform
        self._refresh_view = refresh_view
        self._available = bool(gateway.keepers_available())
        self._state = _State()

    def reset(self) -> None:
        self._state = _State()

    def _comparing_take(self, context: KeeperContext) -> Optional[RegisteredTake]:
        return context.take if self._available and context.can_act_on_take else None

    def show_keeper_selection(self) -> None:
        take = self._comparing_take(self._context())
        if take is not None:
            self._perform(
                "Opening keeper selection…",
                partial(self._gateway.get_keeper_selection, take.song_passage),
                self._opened_selection,
            )

    def _opened_selection(self, selection: KeeperSelection) -> str:
        saved = selection.saved
        self._state = _State(
            rubrics=selection.rubrics,
            finalists=None if saved is None else saved.shortlist,
            finalist_heading="Saved shortlist",
            keeper=None if saved is None else saved.keeper,
        )
        return "Keeper selection opened."

    def record_rubric_review(self, judgment: RubricJudgment) -> None:
        context = self._context()
        take = self._comparing_take(context)
        if take is not None and context.audio is not None:
            self._perform(
                "Saving rubric review…",
                partial(
                    self._gateway.record_rubric_review,
                    take.performance.audio,
                    judgment,
                    context.blind_review_id if judgment.cite_blind_review else None,
                ),
                self._saved_rubric_review,
            )

    def _saved_rubric_review(self, rubric: Rubric) -> str:
        state = self._state
        self._state = _State(
            rubrics=tuple(dict.fromkeys((*state.rubrics, rubric))),
            keeper=state.keeper,
        )
        return "Rubric review saved."

    def compare_finalists(
        self, rubric_name: str, rubric_revision: str, count: int
    ) -> None:
        take = self._comparing_take(self._context())
        if take is not None:
            self._perform(
                "Comparing finalists…",
                partial(
                    self._gateway.compare_finalists,
                    take.song_passage,
                    rubric_name,
                    rubric_revision,
                    count,
                ),
                self._compared_finalists,
            )

    def _compared_finalists(self, comparison: FinalistComparison) -> str:
        finalists, selection = comparison.finalists, comparison.selection
        saved = selection.saved
        self._state = _State(
            rubrics=selection.rubrics,
            finalists=finalists,
            keeper=None if saved is None else saved.keeper,
        )
        return (
            "Finalists listed."
            if finalists.entries
            else "No eligible revisions for this rubric."
        )

    def select_finalist(self, index: int) -> None:
        finalists = self._state.finalists
        if self._context().idle and finalists is not None:
            selected = index if index in range(len(finalists.entries)) else None
            self._state = replace(self._state, finalist_index=selected)
            self._refresh_view()

    def audition_finalist(self) -> None:
        selected = self._state.selected_finalist
        if selected is not None:
            self._audition(selected.recording, "finalist")

    def audition_keeper(self) -> None:
        keeper = self._state.keeper
        if keeper is not None:
            self._audition(keeper.recording, "keeper")

    def _audition(self, recording: AudioRevisionReference, role: str) -> None:
        context = self._context()
        if self._comparing_take(context) is not None:
            self._perform(
                f"Opening {role} audio…",
                partial(
                    self._gateway.audition_audio_revision, recording, context.audio
                ),
                partial(self._play_audio, status=f"Playing {role}."),
            )

    def _play_audio(self, audio: AudioLoad, status: str) -> str:
        if audio.audio is None:
            return audio.error
        self._playback.play(audio.audio.wav, None)
        return status

    def choose_keeper(self) -> None:
        take = self._comparing_take(self._context())
        finalists, finalist = self._state.finalists, self._state.selected_finalist
        if take is not None and finalists is not None and finalist is not None:
            review_ids = tuple(item.review_id for item in finalists.entries)
            self._perform(
                "Saving keeper…",
                partial(
                    self._gateway.choose_keeper,
                    take.song_passage,
                    finalist.recording,
                    review_ids,
                ),
                self._saved_keeper,
            )

    def _saved_keeper(self, saved: SavedKeeper) -> str:
        self._state = replace(
            self._state,
            finalists=saved.shortlist,
            finalist_heading="Saved shortlist",
            keeper=saved.keeper,
        )
        return "Keeper saved."

    def export_keeper(self, choose_destination: Callable[[], str]) -> None:
        take = self._comparing_take(self._context())
        keeper = self._state.keeper
        if take is None or keeper is None:
            return
        destination = choose_destination()
        if destination:
            self._perform(
                "Exporting keeper…",
                partial(
                    self._gateway.export_keeper,
                    take.song_passage,
                    keeper.recording,
                    destination,
                ),
                _exported_keeper,
            )

    def view(self, context: KeeperContext) -> KeeperPaneVm:
        state = self._state
        finalists, selected, saved = (
            state.finalists,
            state.selected_finalist,
            state.keeper,
        )
        take = context.take
        entries = () if finalists is None else finalists.entries
        can_compare = self._comparing_take(context) is not None
        rubric_label = ""
        if finalists is not None:
            rubric = finalists.rubric
            rubric_label = (
                f"{state.finalist_heading} · {rubric.name} · revision {rubric.revision}"
            )
        return KeeperPaneVm(
            available=self._available,
            audio_reference=None
            if take is None
            else (take.take_id, take.audio_revision),
            can_compare=can_compare,
            can_review=can_compare and context.audio is not None,
            can_cite_blind_review=context.blind_review_id is not None,
            has_repair_joins=context.has_repair_joins,
            rubrics=state.rubrics,
            finalist_rubric=rubric_label,
            finalist_labels=tuple(_finalist_description(item) for item in entries),
            finalist_index=state.finalist_index,
            finalist_evidence="" if selected is None else selected.reason,
            can_act_on_finalist=can_compare and selected is not None,
            keeper_label="No keeper shown for this song passage."
            if saved is None
            else f"Keeper · {_finalist_description(saved)}",
            can_act_on_keeper=can_compare and saved is not None,
        )


def _exported_keeper(destination: str) -> str:
    return f"Keeper exported. {destination}"


def _finalist_description(finalist: Finalist) -> str:
    return f"{finalist.take_id} · {finalist.audio_revision} · {finalist.score}/100"
