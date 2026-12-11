"""Presentation policy for browsing, reviewing and auditioning takes."""

from collections.abc import Callable
from dataclasses import dataclass, replace
from datetime import datetime
from enum import Enum, auto
from functools import partial
from typing import Optional, Union

from reactivex import Observable, operators
from reactivex.subject import BehaviorSubject

from .take_review_gateway_contract import (
    AudioLoad,
    AudioPlayback,
    AudioRevision,
    AuditionAudio,
    AuditionWindow,
    Finalist,
    FinalistComparison,
    Finalists,
    Finding,
    KeeperSelection,
    OpenedReview,
    OpenedTake,
    RegisteredTake,
    ReviewSummary,
    Rubric,
    RubricJudgment,
    SavedReview,
    SavedReviewResult,
    SongPassageTakes,
    TakeReviewGateway,
)

_OUTCOME_TEXT = {
    "match": "Matches arrangement",
    "omission": "Omitted lyrics",
    "inconclusive": "Inconclusive",
    "lyric_differences": "Lyric differences",
}
_UNRESOLVED_LYRIC_DIFFERENCE = "Unresolved lyric difference"
_REPAIR_JOIN_CONTEXT_MS = 1000


@dataclass(frozen=True)
class SongPassageRow:
    label: str
    take_ids: tuple[str, ...]


@dataclass(frozen=True)
class ReviewRow:
    review_id: str
    label: str


@dataclass(frozen=True)
class AudioRevisionRow:
    revision: str
    label: str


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
    can_export: bool


@dataclass(frozen=True)
class TakeReviewVm:
    take_id: str
    saved_review_id: str
    status: str
    evidence: str
    arrangement: str
    catalog: tuple[SongPassageRow, ...]
    history: tuple[ReviewRow, ...]
    findings: tuple[str, ...]
    finding_index: Optional[int]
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
    audio_revisions: tuple[AudioRevisionRow, ...]
    selected_audio_revision: Optional[str]
    repair_joins: tuple[int, ...]
    repair_join_index: int
    register_repair_enabled: bool
    play_repair_join_enabled: bool
    keepers: KeeperPaneVm


class _ScreenPhase(Enum):
    IDLE = auto()
    WORKING = auto()
    FINISHING = auto()
    CLOSED = auto()


@dataclass(frozen=True)
class _State:
    listener_available: bool
    keepers_available: bool
    take_id: str = ""
    saved_review_id: str = ""
    status: str = ""
    catalog: tuple[SongPassageRow, ...] = ()
    browsed_take_id: Optional[str] = None
    take: Optional[RegisteredTake] = None
    history: tuple[ReviewSummary, ...] = ()
    history_review_id: Optional[str] = None
    review: Optional[SavedReview] = None
    finding_index: Optional[int] = None
    repair_join_index: int = 0
    audio: Optional[AuditionAudio] = None
    phase: _ScreenPhase = _ScreenPhase.IDLE
    rubric_options: tuple[Rubric, ...] = ()
    finalists: Optional[Finalists] = None
    finalist_index: Optional[int] = None
    keeper: Optional[Finalist] = None

    @property
    def idle(self) -> bool:
        return self.phase is _ScreenPhase.IDLE

    @property
    def can_act_on_take(self) -> bool:
        return self.idle and self.take is not None and self.take_id == self.take.take_id

    @property
    def can_review(self) -> bool:
        return self.listener_available and self.can_act_on_take

    @property
    def comparing_take(self) -> Optional[RegisteredTake]:
        return self.take if self.keepers_available and self.can_act_on_take else None

    @property
    def selected_finalist(self) -> Optional[Finalist]:
        if self.finalists is None or self.finalist_index is None:
            return None
        return self.finalists.entries[self.finalist_index]

    @property
    def repair_joins(self) -> tuple[int, ...]:
        revision = _selected_audio_revision(self.take)
        return () if revision is None else revision.join_cues_ms

    @property
    def findings(self) -> tuple[Finding, ...]:
        return self.review.findings if self.review is not None else ()

    @property
    def selected_finding(self) -> Optional[Finding]:
        return (
            self.findings[self.finding_index]
            if self.finding_index is not None
            else None
        )


class TakeReviewPresenter:
    def __init__(self, gateway: TakeReviewGateway, playback: AudioPlayback) -> None:
        self._gateway = gateway
        self._playback = playback
        self._state = BehaviorSubject(
            _State(
                gateway.listener_available(),
                keepers_available=bool(gateway.keepers_available()),
            )
        )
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

    def select_finding(self, index: int) -> None:
        state = self._state.value
        if state.idle and index in range(len(state.findings)):
            self._state.on_next(replace(state, finding_index=index))

    def select_audio_revision(self, audio_revision: str) -> None:
        state = self._state.value
        take = state.take
        if (
            take is None
            or not state.can_act_on_take
            or audio_revision == take.audio_revision
        ):
            return
        self._perform(
            "Opening audio revision…",
            partial(
                self._gateway.open_take,
                take.take_id,
                state.audio,
                audio_revision=audio_revision,
            ),
            self._opened_take,
        )

    def select_repair_join(self, index: int) -> None:
        state = self._state.value
        if state.idle and index in range(len(state.repair_joins)):
            self._state.on_next(replace(state, repair_join_index=index))

    def register_repair(self, join_text: str, choose_source: Callable[[], str]) -> None:
        state = self._state.value
        take = state.take
        if take is None or not state.can_act_on_take:
            return
        try:
            joins = (
                tuple(int(part) for part in join_text.split(","))
                if join_text.strip()
                else ()
            )
        except ValueError:
            self._show_status(
                "Enter join times as whole milliseconds separated by commas."
            )
            return
        source = choose_source()
        if source:
            self._perform(
                "Recording repair…",
                partial(
                    self._gateway.register_repair,
                    take.take_id,
                    take.audio_revision,
                    source,
                    joins,
                ),
                partial(self._opened_take, status="Repair recorded."),
            )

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

    def _opened_take(self, result: OpenedTake, status: str = "Take opened.") -> _State:
        return replace(
            self._state.value,
            take=result.take,
            take_id=result.take.take_id,
            review=None,
            finding_index=None,
            repair_join_index=0,
            history=result.history,
            history_review_id=None,
            audio=result.audio.audio,
            status=_audio_status(status, result.audio.error),
            rubric_options=(),
            finalists=None,
            finalist_index=None,
            keeper=None,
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
            state = replace(
                state,
                take=None,
                history=(),
                history_review_id=None,
                rubric_options=(),
                finalists=None,
                finalist_index=None,
                keeper=None,
            )
        return replace(
            state,
            review=review,
            finding_index=0 if review.findings else None,
            saved_review_id=review.review_id,
            audio=result.audio.audio,
            status=_audio_status(status, result.audio.error),
        )

    def _saved_review(self, result: SavedReviewResult) -> _State:
        status = (
            "Review saved. Could not refresh saved reviews."
            if result.history is None
            else "Review saved."
        )
        state = self._opened_review(result.opened_review, status=status)
        if state.take is None or result.history is None:
            return state
        return replace(state, history=result.history, history_review_id=None)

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

    def show_keeper_selection(self) -> None:
        take = self._state.value.comparing_take
        if take is not None:
            self._perform(
                "Opening keeper selection…",
                partial(self._gateway.get_keeper_selection, take),
                self._keeper_selection,
            )

    def _keeper_selection(self, selection: KeeperSelection) -> _State:
        saved = selection.saved
        return replace(
            self._state.value,
            rubric_options=selection.rubrics,
            finalists=saved,
            finalist_index=None,
            keeper=None if saved is None else saved.keeper,
            status="Keeper selection opened.",
        )

    def record_rubric_review(self, judgment: RubricJudgment) -> None:
        state = self._state.value
        take = state.comparing_take
        if take is not None and state.audio is not None:
            supporting_review = (
                _supporting_blind_review(state) if judgment.cite_blind_review else None
            )
            self._perform(
                "Saving rubric review…",
                partial(
                    self._gateway.record_rubric_review,
                    take,
                    judgment,
                    supporting_review,
                ),
                self._saved_rubric_review,
            )

    def _saved_rubric_review(self, rubric: Rubric) -> _State:
        state = self._state.value
        return replace(
            state,
            rubric_options=tuple(dict.fromkeys((*state.rubric_options, rubric))),
            finalists=None,
            finalist_index=None,
            status="Rubric review saved.",
        )

    def compare_finalists(
        self, rubric_name: str, rubric_revision: str, count: int
    ) -> None:
        take = self._state.value.comparing_take
        if take is not None:
            self._perform(
                "Comparing finalists…",
                partial(
                    self._gateway.compare_finalists,
                    take,
                    rubric_name,
                    rubric_revision,
                    count,
                ),
                self._compared_finalists,
            )

    def _compared_finalists(self, comparison: FinalistComparison) -> _State:
        state = self._keeper_selection(comparison.selection)
        finalists = comparison.finalists
        return replace(
            state,
            finalists=finalists,
            status="Finalists listed."
            if finalists.entries
            else "No eligible revisions for this rubric.",
        )

    def select_finalist(self, index: int) -> None:
        state = self._state.value
        finalists = state.finalists
        if state.idle and finalists is not None:
            selected = index if index in range(len(finalists.entries)) else None
            self._state.on_next(replace(state, finalist_index=selected))

    def audition_finalist(self) -> None:
        state = self._state.value
        finalist = state.selected_finalist
        if state.comparing_take is not None and finalist is not None:
            self._perform(
                "Opening finalist audio…",
                partial(self._gateway.audition_finalist, finalist, state.audio),
                self._play_finalist,
            )

    def _play_finalist(self, audio: AudioLoad) -> _State:
        state = self._state.value
        if audio.audio is None:
            return replace(state, status=audio.error)
        self._playback.play(audio.audio.wav, None)
        return replace(state, status="Playing finalist.")

    def choose_keeper(self) -> None:
        state = self._state.value
        finalists = state.finalists
        finalist = state.selected_finalist
        if (
            state.comparing_take is not None
            and finalists is not None
            and finalist is not None
        ):
            review_ids = tuple(item.review_id for item in finalists.entries)
            self._perform(
                "Saving keeper…",
                partial(self._gateway.choose_keeper, finalist, review_ids),
                self._saved_keeper,
            )

    def _saved_keeper(self, finalists: Finalists) -> _State:
        return replace(
            self._state.value,
            finalists=finalists,
            keeper=finalists.keeper,
            status="Keeper saved.",
        )

    def export_keeper(self, choose_destination: Callable[[], str]) -> None:
        state = self._state.value
        take = state.comparing_take
        keeper = state.keeper
        if take is None or keeper is None:
            return
        destination = choose_destination()
        if destination:
            self._perform(
                "Exporting keeper…",
                partial(self._gateway.export_keeper, take, keeper, destination),
                self._exported_keeper,
            )

    def _exported_keeper(self, destination: str) -> _State:
        return replace(self._state.value, status=f"Keeper exported. {destination}")

    def play_take(self) -> None:
        self._play(None, "Playing take.")

    def play_finding(self) -> None:
        finding = self._state.value.selected_finding
        if finding is not None and finding.audition_window is not None:
            self._play(finding.audition_window, "Playing audition window.")

    def play_repair_join(self) -> None:
        state = self._state.value
        revision = _selected_audio_revision(state.take)
        if (
            revision is None
            or revision.duration_ms is None
            or not revision.join_cues_ms
        ):
            return
        join = revision.join_cues_ms[state.repair_join_index]
        window = AuditionWindow(
            max(0, join - _REPAIR_JOIN_CONTEXT_MS),
            min(revision.duration_ms, join + _REPAIR_JOIN_CONTEXT_MS),
            "precise",
        )
        self._play(window, "Playing repair join.")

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
    finding = state.selected_finding
    can_play = state.idle and state.audio is not None
    return TakeReviewVm(
        take_id=state.take_id,
        saved_review_id=state.saved_review_id,
        status=state.status,
        evidence=_evidence_text(take, state.review, finding),
        arrangement="" if take is None else _arrangement_text(take),
        catalog=state.catalog,
        history=tuple(_review_row(summary) for summary in state.history),
        findings=tuple(_finding_label(item) for item in state.findings),
        finding_index=state.finding_index,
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
        play_finding_enabled=(
            can_play and finding is not None and finding.audition_window is not None
        ),
        export_enabled=can_play and state.review is not None,
        closed=state.phase is _ScreenPhase.CLOSED,
        audio_revisions=() if take is None else _revision_rows(take),
        selected_audio_revision=None if take is None else take.audio_revision,
        repair_joins=state.repair_joins,
        repair_join_index=state.repair_join_index,
        register_repair_enabled=state.can_act_on_take,
        play_repair_join_enabled=can_play and bool(state.repair_joins),
        keepers=_keeper_view(state),
    )


def _supporting_blind_review(state: _State) -> Optional[str]:
    review, take = state.review, state.take
    return review.review_id if review is not None and take is not None else None


def _finalist_description(finalist: Finalist) -> str:
    return f"{finalist.take_id} · {finalist.audio_revision} · {finalist.score}/100"


def _keeper_view(state: _State) -> KeeperPaneVm:
    finalists = state.finalists
    take = state.take
    entries = () if finalists is None else finalists.entries
    selected, saved = state.selected_finalist, state.keeper
    can_compare = state.comparing_take is not None
    rubric_label = ""
    if finalists is not None:
        list_label = "Saved shortlist" if finalists.keeper is not None else "Comparison"
        rubric = finalists.rubric
        rubric_label = f"{list_label} · {rubric.name} · revision {rubric.revision}"
    return KeeperPaneVm(
        available=state.keepers_available,
        audio_reference=None if take is None else (take.take_id, take.audio_revision),
        can_compare=can_compare,
        can_review=can_compare and state.audio is not None,
        can_cite_blind_review=_supporting_blind_review(state) is not None,
        has_repair_joins=bool(state.repair_joins),
        rubrics=state.rubric_options,
        finalist_rubric=rubric_label,
        finalist_labels=tuple(_finalist_description(item) for item in entries),
        finalist_index=state.finalist_index,
        finalist_evidence="" if selected is None else selected.reason,
        can_act_on_finalist=can_compare and selected is not None,
        keeper_label="No keeper shown for this song passage."
        if saved is None
        else (f"Keeper · {_finalist_description(saved)}"),
        can_export=can_compare and saved is not None,
    )


def _selected_audio_revision(take: Optional[RegisteredTake]) -> Optional[AudioRevision]:
    if take is None:
        return None
    return next(
        (item for item in take.audio_revisions if item.revision == take.audio_revision),
        None,
    )


def _revision_rows(take: RegisteredTake) -> tuple[AudioRevisionRow, ...]:
    return tuple(
        AudioRevisionRow(
            item.revision, f"Repair {position}" if position else "Original"
        )
        for position, item in enumerate(take.audio_revisions)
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
    date = datetime.fromisoformat(summary.created_at).strftime("%Y-%m-%d %H:%M:%S UTC")
    return ReviewRow(
        summary.review_id,
        f"{date} · {_OUTCOME_TEXT[summary.outcome]} · {summary.listener} · "
        f"{source} · {summary.review_id}",
    )


def _arrangement_text(take: RegisteredTake) -> str:
    lines: list[str] = []
    for placement in take.placements:
        if placement.echo_of is not None:
            repeat = f" (echo of placement {placement.echo_of + 1})"
        else:
            repeat = " (repeat)" if placement.repeat else ""
        overlap = ""
        if placement.overlaps_with is not None:
            voice = take.placements[placement.overlaps_with].voice
            overlap = f" (overlaps {voice})"
        lines.append(
            f"{placement.section} · {placement.voice}{repeat}{overlap}: "
            f"{' '.join(placement.words)}"
        )
    return "\n".join(lines)


def _evidence_text(
    take: Optional[RegisteredTake],
    review: Optional[SavedReview],
    finding: Optional[Finding],
) -> str:
    revision = _selected_audio_revision(take)
    parent = (
        ()
        if revision is None or revision.parent_revision is None
        else (f"Parent audio revision: {revision.parent_revision}",)
    )
    if review is None:
        return "" if take is None else "\n".join((*_revision_lines(take), *parent))

    lines = [f"Outcome: {_OUTCOME_TEXT[review.outcome]}"]
    if finding is not None:
        lines.extend(_finding_evidence(finding))
        if finding.voices:
            lines.append(_vocal_parts(finding))
        lines.append(f"Audition window: {_window_label(finding.audition_window)}")
    lines.extend(
        (
            "",
            f"Review: {review.review_id}",
            *_revision_lines(review),
            *parent,
            f"Listener: {review.listener} · {review.evidence_source.replace('_', ' ')}",
            "",
            f"Observed words: {' '.join(review.observed_words)}",
        )
    )
    return "\n".join(lines)


def _finding_evidence(finding: Finding) -> tuple[str, ...]:
    expected = " ".join(finding.expected_words)
    if not finding.observed_words:
        unit = "word" if len(finding.expected_words) == 1 else "phrase"
        return (
            f"Missing {unit}: {expected}",
            f"Arrangement {_placement_label(finding, ': ')}",
        )
    lyrics = (
        f"Expected lyrics: {expected or 'None'}",
        f"Heard lyrics: {' '.join(finding.observed_words)}",
    )
    if finding.unresolved:
        return (_unresolved_label(finding), *lyrics)
    if finding.expected_words:
        return (
            "Substituted lyrics",
            *lyrics,
            f"Arrangement {_placement_label(finding, ': ')}",
        )
    return ("Extra lyrics", *lyrics)


def _finding_label(finding: Finding) -> str:
    expected = " ".join(finding.expected_words)
    if finding.unresolved:
        return f"{_unresolved_label(finding)} · {expected}"
    if not finding.observed_words:
        return f"{expected} · {_placement_label(finding, ' ')}"
    heard = " ".join(finding.observed_words)
    if finding.expected_words:
        return f"Substituted lyrics · {expected} → {heard} · {_placement_label(finding, ' ')}"
    return f"Extra lyrics · {heard}"


def _unresolved_label(finding: Finding) -> str:
    return (
        "Vocal attribution unclear"
        if len(finding.voices) > 1
        else _UNRESOLVED_LYRIC_DIFFERENCE
    )


def _vocal_parts(finding: Finding) -> str:
    label = "Vocal part"
    if finding.unresolved and len(finding.voices) > 1:
        label = "Possible vocal parts"
    return f"{label}: {', '.join(finding.voices)}"


def _placement_label(finding: Finding, separator: str) -> str:
    unit = "placement" if len(finding.placement_indexes) == 1 else "placements"
    positions = ", ".join(str(index + 1) for index in finding.placement_indexes)
    return f"{unit}{separator}{positions}"


def _window_label(window: Optional[AuditionWindow]) -> str:
    if window is None:
        return "timing unavailable"
    return f"{window.start_ms}–{window.end_ms} ms ({window.precision})"


def _revision_lines(item: Union[RegisteredTake, SavedReview]) -> tuple[str, ...]:
    return (
        f"Take: {item.take_id}",
        f"Audio revision: {item.audio_revision}",
        f"Arrangement: {item.arrangement_id} (revision {item.arrangement_revision})",
    )
