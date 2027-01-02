"""Presentation policy for browsing, reviewing and auditioning takes."""

from collections.abc import Callable
from dataclasses import dataclass, replace
from datetime import datetime
from enum import Enum, auto
from functools import partial
from typing import Optional, cast

from reactivex import Observable, operators
from reactivex.subject import BehaviorSubject

from .keeper_presenter import KeeperContext, KeeperPaneVm, KeeperPresenter
from .take_review_gateway_contract import (
    AudioPlayback,
    AudioRevision,
    AudioRevisionReference,
    AuditionAudio,
    AuditionWindow,
    Finding,
    KeeperGateway,
    OpenedReview,
    OpenedTake,
    PerformanceReference,
    PlacementOrigin,
    RegisteredTake,
    RetainedTakes,
    ReviewSummary,
    SavedReview,
    SavedReviewResult,
    Screening,
    SongPassageCleanupResult,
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
    delete_take_enabled: bool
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
    def __init__(
        self,
        gateway: TakeReviewGateway,
        playback: AudioPlayback,
        *,
        keeper_gateway: KeeperGateway,
    ) -> None:
        self._arrivals: dict[AudioRevisionReference, ReviewSummary] = {}
        self._refresh_pending = False
        self._gateway = gateway
        self._playback = playback
        self._state = BehaviorSubject(_State(gateway.listener_available()))
        self._keepers = KeeperPresenter(
            keeper_gateway,
            playback,
            self._keeper_context,
            self._perform_keeper_operation,
            self._refresh_view,
        )
        self._vm = self._state.pipe(
            operators.map(
                lambda state: _to_view_model(
                    state, self._keepers.view(_keeper_context(state))
                )
            )
        )
        playback.on_error(self._show_status)

    @property
    def vm(self) -> Observable[TakeReviewVm]:
        return self._vm

    @property
    def keepers(self) -> KeeperPresenter:
        return self._keepers

    def _keeper_context(self) -> KeeperContext:
        return _keeper_context(self._state.value)

    def _perform_keeper_operation[Result](
        self,
        status: str,
        operation: Callable[[Callable[[Result], None], Callable[[str], None]], None],
        apply: Callable[[Result], str],
    ) -> None:
        self._perform(
            status,
            operation,
            lambda result: replace(self._state.value, status=apply(result)),
        )

    def _refresh_view(self) -> None:
        self._state.on_next(self._state.value)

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
                self._gateway.open_audio_revision,
                take.take_id,
                audio_revision,
                state.audio,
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

    def review_saved(self, ref: AudioRevisionReference, summary: ReviewSummary) -> None:
        """A listen can finish between reading history and rendering it."""
        state = self._state.value
        if state.idle:
            updated = _with_review(state, ref, summary)
            if updated is not state:
                self._state.on_next(updated)
        else:
            self._arrivals[ref] = summary

    def refresh_catalog(self) -> None:
        """A committed take can arrive while another review operation owns the worker."""
        state = self._state.value
        if not state.idle:
            self._refresh_pending = True
            return
        self._state.on_next(replace(state, phase=_ScreenPhase.WORKING))
        self._gateway.browse_takes(partial(self._complete, self._refreshed), self._fail)

    def _refreshed(self, passages: tuple[SongPassageTakes, ...]) -> _State:
        state = self._state.value
        listed = self._catalog(passages)
        return replace(
            listed,
            browsed_take_id=state.browsed_take_id,
            status=state.status if state.catalog else listed.status,
        )

    def delete_take(self, confirm: Callable[[str, str, str], bool]) -> None:
        state = self._state.value
        take = state.take
        if take is None or not state.can_act_on_take:
            return

        self._perform(
            "Preparing to delete take…",
            partial(
                self._gateway.delete_take,
                take.take_id,
                partial(
                    self._confirm_deletion_if_open,
                    confirm,
                    f"Delete take {take.take_id}?",
                ),
            ),
            partial(self._take_deleted, take.take_id),
        )

    def clean_up_song_passage(
        self,
        choose_retention: Callable[[], Optional[RetainedTakes]],
        confirm: Callable[[str, str, str], bool],
    ) -> None:
        state = self._state.value
        take = state.take
        if take is None or not state.can_act_on_take:
            return
        retention = choose_retention()
        if retention is None:
            return
        self._perform(
            "Preparing song passage cleanup…",
            partial(
                self._gateway.clean_up_song_passage,
                take.song_passage,
                retention,
                partial(
                    self._confirm_deletion_if_open,
                    confirm,
                    "Remove other takes from this song passage?",
                ),
            ),
            self._song_passage_cleaned_up,
        )

    def _confirm_deletion_if_open(
        self,
        confirm: Callable[[str, str, str], bool],
        question: str,
        summary: str,
        details: str,
    ) -> bool:
        return self._state.value.phase is _ScreenPhase.WORKING and confirm(
            question, summary, details
        )

    def _take_deleted(self, take_id: str, deleted: bool) -> _State:
        if not deleted:
            return replace(self._state.value, status="Deletion canceled.")
        return self._after_take_removal((take_id,), "Take deleted.")

    def _song_passage_cleaned_up(self, result: SongPassageCleanupResult) -> _State:
        if not result.removed_take_ids:
            return replace(self._state.value, status=result.status)
        return self._after_take_removal(result.removed_take_ids, result.status)

    def _after_take_removal(
        self, removed_take_ids: tuple[str, ...], status: str
    ) -> _State:
        state = self._state.value
        self._keepers.reset()
        catalog = []
        for passage in state.catalog:
            remaining = tuple(
                item for item in passage.take_ids if item not in removed_take_ids
            )
            if remaining:
                catalog.append(replace(passage, take_ids=remaining))
        return _State(state.listener_available, status=status, catalog=tuple(catalog))

    def _catalog(self, passages: tuple[SongPassageTakes, ...]) -> _State:
        rows = tuple(_song_passage_row(group) for group in passages)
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
        self._keepers.reset()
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
        if take is not None and take.performance != review.performance:
            self._keepers.reset()
            state = replace(
                state,
                take=None,
                history=(),
                history_review_id=None,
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
        self._idle(apply(result))

    def _idle(self, state: _State) -> None:
        for ref, summary in self._arrivals.items():
            state = _with_review(state, ref, summary)
        self._arrivals.clear()
        self._state.on_next(replace(state, phase=_ScreenPhase.IDLE))
        if self._refresh_pending:
            self._refresh_pending = False
            self.refresh_catalog()

    def _fail(self, message: str) -> None:
        self._idle(replace(self._state.value, status=message))

    def _show_status(self, message: str) -> None:
        self._state.on_next(replace(self._state.value, status=message))


def _with_review(
    state: _State, ref: AudioRevisionReference, summary: ReviewSummary
) -> _State:
    if (
        state.take is None
        or state.take.performance.audio != ref
        or summary in state.history
    ):
        return state
    history = sorted(
        (*state.history, summary), key=lambda item: item.created_at, reverse=True
    )
    return replace(state, history=tuple(history))


def _keeper_context(state: _State) -> KeeperContext:
    return KeeperContext(
        take=state.take,
        audio=state.audio,
        blind_review_id=state.review.review_id if state.review and state.take else None,
        has_repair_joins=bool(state.repair_joins),
        idle=state.idle,
        can_act_on_take=state.can_act_on_take,
    )


def _to_view_model(state: _State, keepers: KeeperPaneVm) -> TakeReviewVm:
    take = state.take
    finding = state.selected_finding
    can_play = state.idle and state.audio is not None
    revision = _selected_audio_revision(take)
    parent = None if revision is None else revision.parent_revision
    evidence = ""
    if state.review is not None:
        evidence = _review_evidence(state.review, finding, parent)
    elif take is not None:
        evidence = "\n".join(_revision_lines(take.performance, parent))
    return TakeReviewVm(
        take_id=state.take_id,
        saved_review_id=state.saved_review_id,
        status=state.status,
        evidence=evidence,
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
        delete_take_enabled=state.can_act_on_take,
        play_repair_join_enabled=can_play and bool(state.repair_joins),
        keepers=keepers,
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


def _song_passage_row(group: SongPassageTakes) -> SongPassageRow:
    passage = group.song_passage
    return SongPassageRow(
        f"{passage.edition} · words {passage.source_start + 1}–"
        f"{passage.source_stop} · {passage.plan_id} "
        f"(revision {passage.plan_revision})",
        group.take_ids,
    )


def _arrangement_text(take: RegisteredTake) -> str:
    lines: list[str] = []
    for placement in take.placements:
        match placement.origin:
            case PlacementOrigin.ECHO:
                origin = f" (echo of placement {cast(int, placement.echo_of) + 1})"
            case PlacementOrigin.REFRAIN:
                origin = " (custom refrain)"
            case PlacementOrigin.REPEAT:
                origin = " (repeat)"
            case PlacementOrigin.FIRST_USE:
                origin = ""
        overlap = ""
        if placement.overlaps_with is not None:
            voice = take.placements[placement.overlaps_with].voice
            overlap = f" (overlaps {voice})"
        lines.append(
            f"{placement.section} · {placement.voice}{origin}{overlap}: "
            f"{' '.join(placement.words)}"
        )
    if request := take.generation:
        lines.extend(
            (
                "",
                "Original performance",
                f"{request.generator} · {request.settings}",
                "",
                "Approved prompt",
                request.approved_prompt,
                "Prompt not sent"
                if request.sent_prompt is None
                else "Prompt sent verbatim",
                "",
                "Lyrics sent",
                request.lyrics,
                "",
                f"Run · {request.run_id}",
                f"Operation · {request.operation_id}",
            )
        )
    return "\n".join(lines)


def _review_evidence(
    review: SavedReview, finding: Optional[Finding], parent: Optional[str]
) -> str:
    lines = [f"Outcome: {_OUTCOME_TEXT[review.outcome]}"]
    if finding is not None:
        lines.extend(_finding_evidence(finding))
        if finding.voices:
            lines.append(_vocal_parts(finding))
        lines.append(f"Audition window: {_window_label(finding.audition_window)}")
        lines.append(finding.investigation)
    lines.extend(
        (
            f"Listener: {review.listener} · {review.evidence_source.replace('_', ' ')}",
            "",
            *_screening_lines(review.screening),
            "",
            f"Review: {review.review_id}",
            *_revision_lines(review.performance, parent),
            "",
            f"Observed words: {' '.join(review.observed_words)}",
        )
    )
    return "\n".join(lines)


def _screening_lines(screening: Screening) -> tuple[str, ...]:
    return (
        f"Current rubric · {screening.rubric_name} · revision {screening.rubric_revision}",
        *(
            f"{item.criterion} · {item.judgment.capitalize()} · {item.reason}"
            for item in screening.assessments
        ),
        "Screening leaves eligibility and ranking open.",
    )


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


def _revision_lines(
    reference: PerformanceReference, parent: Optional[str]
) -> tuple[str, ...]:
    audio, arrangement = reference
    lines = (
        f"Take: {audio.take_id}",
        f"Audio revision: {audio.revision}",
        f"Arrangement: {arrangement.arrangement_id} (revision {arrangement.revision})",
    )
    return (*lines, f"Parent audio revision: {parent}") if parent is not None else lines
