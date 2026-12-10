"""Presentation policy for browsing, reviewing and auditioning takes."""

from collections.abc import Callable
from dataclasses import dataclass, replace
from enum import Enum, auto
from functools import partial
from operator import attrgetter
from typing import Optional, Union

from reactivex import Observable, operators
from reactivex.subject import BehaviorSubject

from .take_review_gateway_contract import (
    AudioPlayback,
    AuditionAudio,
    AuditionWindow,
    OpenedReview,
    OpenedTake,
    RegisteredTake,
    ReviewSummary,
    SavedReview,
    SongPassageTakes,
    TakeReviewGateway,
)

_OUTCOME_TEXT = {
    "match": "Matches arrangement",
    "omission": "Omitted word",
    "inconclusive": "Inconclusive",
}


@dataclass(frozen=True)
class SongPassageRow:
    label: str
    take_ids: tuple[str, ...]


@dataclass(frozen=True)
class ReviewRow:
    review_id: str
    label: str


@dataclass(frozen=True)
class TakeReviewVm:
    take_id: str
    saved_review_id: str
    status: str
    evidence: str
    arrangement: str
    catalog: tuple[SongPassageRow, ...]
    history: tuple[ReviewRow, ...]
    history_hint: str
    history_hint_visible: bool
    browsed_take_id: Optional[str]
    history_review_id: Optional[str]
    idle: bool
    review_selected_enabled: bool
    open_browsed_enabled: bool
    open_history_enabled: bool
    play_take_enabled: bool
    play_finding_enabled: bool
    export_enabled: bool
    closed: bool


class _ScreenPhase(Enum):
    IDLE = auto()
    WORKING = auto()
    FINISHING = auto()
    CLOSED = auto()


@dataclass(frozen=True)
class _State:
    listener_available: bool
    take_id: str = ""
    saved_review_id: str = ""
    status: str = ""
    catalog: tuple[SongPassageRow, ...] = ()
    browsed_take_id: Optional[str] = None
    take: Optional[RegisteredTake] = None
    history: tuple[ReviewSummary, ...] = ()
    history_review_id: Optional[str] = None
    review: Optional[SavedReview] = None
    audio: Optional[AuditionAudio] = None
    phase: _ScreenPhase = _ScreenPhase.IDLE

    @property
    def idle(self) -> bool:
        return self.phase is _ScreenPhase.IDLE

    @property
    def can_review(self) -> bool:
        return (
            self.idle
            and self.listener_available
            and self.take is not None
            and self.take_id == self.take.take_id
        )

    @property
    def audition_window(self) -> Optional[AuditionWindow]:
        if self.review is None or not self.review.findings:
            return None
        return self.review.findings[0].audition_window


class TakeReviewPresenter:
    def __init__(self, gateway: TakeReviewGateway, playback: AudioPlayback) -> None:
        self._gateway = gateway
        self._playback = playback
        self._state = BehaviorSubject(_State(gateway.listener_available()))
        self._vm = self._state.pipe(operators.map(_to_view_model))
        playback.on_error(self._show_status)

    @property
    def vm(self) -> Observable[TakeReviewVm]:
        return self._vm

    def take_id_edited(self, text: str) -> None:
        self._state.on_next(replace(self._state.value, take_id=text))

    def saved_id_edited(self, text: str) -> None:
        self._state.on_next(replace(self._state.value, saved_review_id=text))

    def select_browsed_take(self, take_id: Optional[str]) -> None:
        self._state.on_next(replace(self._state.value, browsed_take_id=take_id))

    def select_history_review(self, review_id: Optional[str]) -> None:
        self._state.on_next(replace(self._state.value, history_review_id=review_id))

    def browse(self) -> None:
        self._perform(
            "Loading registered takes…", self._gateway.browse_takes, self._catalog
        )

    def _catalog(self, passages: tuple[SongPassageTakes, ...]) -> _State:
        rows = tuple(
            SongPassageRow(
                f"{passage.edition} · words {passage.source_start + 1}–"
                f"{passage.source_stop} · {passage.plan_id} "
                f"(revision {passage.plan_revision})",
                passage.take_ids,
            )
            for passage in passages
        )
        return replace(
            self._state.value,
            catalog=rows,
            browsed_take_id=None,
            status="Takes listed." if rows else "No registered takes.",
        )

    def open_take(self) -> None:
        take_id = self._state.value.take_id
        if not take_id.strip():
            self._show_status("Enter a take ID.")
            return
        self._open_take(take_id)

    def open_browsed_take(self) -> None:
        take_id = self._state.value.browsed_take_id
        if take_id is not None:
            self._open_take(take_id)

    def _open_take(self, take_id: str) -> None:
        self._perform(
            "Opening take…",
            partial(self._gateway.open_take, take_id, self._state.value.audio),
            self._opened_take,
        )

    def _opened_take(self, result: OpenedTake) -> _State:
        return replace(
            self._state.value,
            take=result.take,
            take_id=result.take.take_id,
            review=None,
            history=result.history,
            history_review_id=None,
            audio=result.audio.audio,
            status=_audio_status("Take opened.", result.audio.error),
        )

    def open_saved_review(self) -> None:
        review_id = self._state.value.saved_review_id.strip()
        if not review_id:
            self._show_status("Enter a saved review ID.")
            return
        self._open_review(review_id)

    def open_history_review(self) -> None:
        review_id = self._state.value.history_review_id
        if review_id is not None:
            self._open_review(review_id)

    def _open_review(self, review_id: str) -> None:
        self._perform(
            "Opening saved review…",
            partial(
                self._gateway.open_saved_review, review_id, self._state.value.audio
            ),
            partial(self._opened_review, status="Saved review opened."),
        )

    def review_selected_take(self) -> None:
        state = self._state.value
        take = state.take
        if take is None or not state.can_review:
            return
        self._perform(
            "Listening to take…",
            partial(
                self._gateway.review_take,
                take.take_id,
                take.audio_revision,
                state.audio,
            ),
            self._saved_review,
        )

    def _opened_review(self, result: OpenedReview, status: str) -> _State:
        state = self._state.value
        review = result.review
        take = state.take
        if take is not None and _reviewed_performance(take) != _reviewed_performance(
            review
        ):
            state = replace(state, take=None, history=(), history_review_id=None)
        return replace(
            state,
            review=review,
            saved_review_id=review.review_id,
            audio=result.audio.audio,
            status=_audio_status(status, result.audio.error),
        )

    def _saved_review(self, result: OpenedReview) -> _State:
        state = self._opened_review(result, status="Review saved.")
        if state.take is None:
            return state
        review = result.review
        summaries = {summary.review_id: summary for summary in state.history}
        summaries[review.review_id] = ReviewSummary(
            review.review_id, review.listener, review.evidence_source, review.outcome
        )
        return replace(
            state,
            history=tuple(sorted(summaries.values(), key=attrgetter("review_id"))),
            history_review_id=None,
        )

    def export_wav(self, choose_destination: Callable[[], str]) -> None:
        state = self._state.value
        review = state.review
        if not state.idle or state.audio is None or review is None:
            return
        destination = choose_destination()
        if destination:
            self._perform(
                "Exporting WAV…",
                partial(
                    self._gateway.export_wav,
                    review.take_id,
                    review.audio_revision,
                    destination,
                ),
                self._exported_wav,
            )

    def _exported_wav(self, destination: str) -> _State:
        return replace(self._state.value, status=f"WAV exported. {destination}")

    def play_take(self) -> None:
        self._play(None, "Playing take.")

    def play_finding(self) -> None:
        window = self._state.value.audition_window
        if window is not None:
            self._play(window, "Playing audition window.")

    def _play(self, window: Optional[AuditionWindow], status: str) -> None:
        state = self._state.value
        if state.idle and state.audio is not None:
            self._show_status(status)
            self._playback.play(state.audio.wav, window)

    def stop_playback(self) -> None:
        self._playback.stop()

    def request_close(self) -> bool:
        state = self._state.value
        if state.phase is _ScreenPhase.CLOSED:
            return True
        self.stop_playback()
        if state.idle:
            return True
        self._state.on_next(
            replace(
                state,
                phase=_ScreenPhase.FINISHING,
                status="Finishing the current operation before closing…",
            )
        )
        return False

    def _perform[Result](
        self,
        status: str,
        operation: Callable[[Callable[[Result], None], Callable[[str], None]], None],
        apply: Callable[[Result], _State],
    ) -> None:
        state = self._state.value
        if not state.idle:
            return
        self.stop_playback()
        self._state.on_next(replace(state, phase=_ScreenPhase.WORKING, status=status))
        operation(partial(self._complete, apply), self._fail)

    def _complete[Result](
        self, apply: Callable[[Result], _State], result: Result
    ) -> None:
        state = self._state.value
        if state.phase is _ScreenPhase.FINISHING:
            self._state.on_next(replace(state, phase=_ScreenPhase.CLOSED))
            return
        self._state.on_next(replace(apply(result), phase=_ScreenPhase.IDLE))

    def _fail(self, message: str) -> None:
        self._state.on_next(
            replace(
                self._state.value,
                phase=_ScreenPhase.IDLE,
                status=message,
            )
        )

    def _show_status(self, message: str) -> None:
        self._state.on_next(replace(self._state.value, status=message))


def _to_view_model(state: _State) -> TakeReviewVm:
    take = state.take
    can_play = state.idle and state.audio is not None
    return TakeReviewVm(
        take_id=state.take_id,
        saved_review_id=state.saved_review_id,
        status=state.status,
        evidence=_evidence_text(take, state.review),
        arrangement="" if take is None else _arrangement_text(take),
        catalog=state.catalog,
        history=tuple(_review_row(summary) for summary in state.history),
        history_hint=(
            "Open a take to see its saved reviews."
            if take is None
            else "No saved reviews for this audio revision."
        ),
        history_hint_visible=not state.history,
        browsed_take_id=state.browsed_take_id,
        history_review_id=state.history_review_id,
        idle=state.idle,
        review_selected_enabled=state.can_review,
        open_browsed_enabled=state.idle and state.browsed_take_id is not None,
        open_history_enabled=state.idle and state.history_review_id is not None,
        play_take_enabled=can_play,
        play_finding_enabled=can_play and state.audition_window is not None,
        export_enabled=can_play and state.review is not None,
        closed=state.phase is _ScreenPhase.CLOSED,
    )


def _reviewed_performance(
    item: Union[RegisteredTake, SavedReview],
) -> tuple[str, str, str, str]:
    return (
        item.take_id,
        item.audio_revision,
        item.arrangement_id,
        item.arrangement_revision,
    )


def _audio_status(status: str, error: str) -> str:
    return f"{status} {error}" if error else status


def _review_row(summary: ReviewSummary) -> ReviewRow:
    source = summary.evidence_source.replace("_", " ")
    return ReviewRow(
        summary.review_id,
        f"{_OUTCOME_TEXT[summary.outcome]} · {summary.listener} · "
        f"{source} · {summary.review_id}",
    )


def _arrangement_text(take: RegisteredTake) -> str:
    lines: list[str] = []
    for placement in take.placements:
        repeat = " (repeat)" if placement.repeat else ""
        lines.append(
            f"{placement.section} · {placement.voice}{repeat}: "
            f"{' '.join(placement.words)}"
        )
    return "\n".join(lines)


def _evidence_text(
    take: Optional[RegisteredTake], review: Optional[SavedReview]
) -> str:
    if review is None:
        return "" if take is None else "\n".join(_revision_lines(take))

    lines = [f"Outcome: {_OUTCOME_TEXT[review.outcome]}"]
    for finding in review.findings:
        lines.append(f"Missing word: {finding.omitted_word}")
        lines.append(f"Arrangement placement: {finding.placement_index + 1}")
        window = finding.audition_window
        if window is None:
            lines.append("Audition window: timing unavailable")
        else:
            lines.append(
                f"Audition window: {window.start_ms}–{window.end_ms} ms "
                f"({window.precision})"
            )
    lines.extend(
        (
            "",
            f"Review: {review.review_id}",
            *_revision_lines(review),
            f"Listener: {review.listener} · {review.evidence_source.replace('_', ' ')}",
            "",
            f"Observed words: {' '.join(review.observed_words)}",
        )
    )
    return "\n".join(lines)


def _revision_lines(item: Union[RegisteredTake, SavedReview]) -> tuple[str, ...]:
    return (
        f"Take: {item.take_id}",
        f"Audio revision: {item.audio_revision}",
        f"Arrangement: {item.arrangement_id} (revision {item.arrangement_revision})",
    )
