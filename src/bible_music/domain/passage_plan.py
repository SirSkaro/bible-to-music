from collections.abc import Iterator
from dataclasses import dataclass
from enum import Enum, auto
from itertools import pairwise
from uuid import uuid4

from .scripture import ScriptureRange, ScriptureText
from .scripture import ScriptureWord as ScriptureWord
from .scripture import WordEnding as WordEnding


class PermittedEnding(Enum):
    ANY_WORD = auto()
    SENTENCE_OR_SEMICOLON = auto()
    SENTENCE = auto()


_ALLOWED_ENDINGS = {
    PermittedEnding.ANY_WORD: frozenset(WordEnding),
    PermittedEnding.SENTENCE_OR_SEMICOLON: frozenset(
        {WordEnding.SENTENCE, WordEnding.SEMICOLON}
    ),
    PermittedEnding.SENTENCE: frozenset({WordEnding.SENTENCE}),
}


@dataclass(frozen=True)
class SongBoundary:
    position: int
    before: ScriptureWord
    after: ScriptureWord | None


@dataclass(frozen=True)
class BibleEdition:
    id: str
    words: tuple[ScriptureWord, ...]

    def boundary_at(self, position: int) -> SongBoundary | None:
        if not 0 < position <= len(self.words):
            return None
        return _boundary_at(self.words, position)


@dataclass(frozen=True)
class SongBoundaryPolicy:
    ending: PermittedEnding
    require_verse_end: bool = False

    def allows(self, word: ScriptureWord) -> bool:
        return self.allows_ending(word.ending, word.verse_end)

    def allows_ending(self, ending: WordEnding, verse_end: bool) -> bool:
        if self.require_verse_end and not verse_end:
            return False
        return ending in _ALLOWED_ENDINGS[self.ending]


class BoundaryConflictKind(Enum):
    PIN = auto()
    PROPOSED_CUT = auto()
    SOURCE_END = auto()


@dataclass(frozen=True)
class BoundaryConflict:
    kind: BoundaryConflictKind
    position: int
    boundary: SongBoundary | None
    legal_alternatives: tuple[SongBoundary, ...]


@dataclass(frozen=True)
class PassagePlanPreview:
    source: ScriptureRange
    pins: frozenset[int]
    legal_cuts: tuple[SongBoundary, ...]
    song_passages: tuple[ScriptureRange, ...]
    conflicts: tuple[BoundaryConflict, ...]


class InvalidPassagePlan(ValueError):
    def __init__(self, preview: PassagePlanPreview) -> None:
        super().__init__(
            "Resolve the boundary conflicts before saving the passage plan."
        )
        self.preview = preview


@dataclass(frozen=True)
class PlannedSongPassage:
    scripture: ScriptureRange
    ending: WordEnding
    verse_end: bool


@dataclass(frozen=True)
class PassagePlanApproval:
    revision: str
    reference: str
    song_passages: tuple[PlannedSongPassage, ...]
    scripture: ScriptureText


@dataclass(frozen=True)
class PassagePlan:
    plan_id: str
    source: ScriptureRange
    policy: SongBoundaryPolicy
    pins: frozenset[int] = frozenset()
    approval: PassagePlanApproval | None = None

    def __post_init__(self) -> None:
        if self.approval is not None:
            self._validate_approval(self.approval)

    def _validate_approval(self, approval: PassagePlanApproval) -> None:
        if not approval.revision or not approval.reference.strip():
            raise ValueError(
                "A saved passage plan needs a revision and source reference."
            )
        partition = tuple(song.scripture for song in approval.song_passages)
        internal_cuts = frozenset(song.stop for song in partition[:-1])
        if partition != _partition(self.source, sorted(internal_cuts)):
            raise ValueError(
                "Song passages must cover the source passage once in order."
            )
        if not self.pins <= internal_cuts:
            raise ValueError("Pinned boundaries must end internal song passages.")
        if len(approval.scripture.words) != self.source.stop - self.source.start:
            raise ValueError("Mapped words must cover the source passage.")
        if any(
            not self.policy.allows_ending(song.ending, song.verse_end)
            for song in approval.song_passages
        ):
            raise ValueError("Each song passage must have a permitted ending.")
        if any(
            not _matches_scripture_ending(
                song, self.source.start, approval.scripture.words
            )
            for song in approval.song_passages
        ):
            raise ValueError("Each song ending must match the mapped Scripture.")

    @classmethod
    def create(
        cls,
        edition: BibleEdition,
        source: ScriptureRange,
        reference: str,
        policy: SongBoundaryPolicy,
        pins: frozenset[int] = frozenset(),
        cuts: frozenset[int] = frozenset(),
        *,
        translation: str,
        pasted_text: str,
    ) -> "PassagePlan":
        preview = preview_source_passage(edition, source, policy, pins, cuts)
        if preview.conflicts:
            raise InvalidPassagePlan(preview)
        songs = tuple(_planned_song(edition, span) for span in preview.song_passages)
        scripture = ScriptureText(
            translation.strip(), pasted_text, edition.words[source.start : source.stop]
        )
        approval = PassagePlanApproval(uuid4().hex, reference.strip(), songs, scripture)
        return cls(uuid4().hex, source, policy, pins, approval)

    @classmethod
    def reconstitute(
        cls,
        plan_id: str,
        source: ScriptureRange,
        policy: SongBoundaryPolicy,
        pins: frozenset[int],
        approval: PassagePlanApproval,
    ) -> "PassagePlan":
        return cls(plan_id, source, policy, pins, approval)

    def preview(
        self, edition: BibleEdition, cuts: frozenset[int] = frozenset()
    ) -> PassagePlanPreview:
        return preview_source_passage(
            edition, self.source, self.policy, self.pins, cuts
        )


def preview_source_passage(
    edition: BibleEdition,
    source: ScriptureRange,
    policy: SongBoundaryPolicy,
    pins: frozenset[int],
    cuts: frozenset[int],
) -> PassagePlanPreview:
    if source.edition != edition.id or source.stop > len(edition.words):
        raise ValueError("The source passage must exist in the selected Bible edition.")

    internal_words = range(source.start, source.stop - 1)
    legal_cuts = tuple(_legal_ends(edition, policy, internal_words))
    legal_positions = {boundary.position for boundary in legal_cuts}
    positions = sorted(pins | cuts)
    conflicts = [
        BoundaryConflict(
            BoundaryConflictKind.PIN
            if position in pins
            else BoundaryConflictKind.PROPOSED_CUT,
            position,
            edition.boundary_at(position),
            legal_cuts,
        )
        for position in positions
        if position not in legal_positions
    ]
    terminal = _boundary_at(edition.words, source.stop)
    if not policy.allows(terminal.before):
        later_words = range(source.stop, len(edition.words))
        later_end = next(_legal_ends(edition, policy, later_words), None)
        alternatives = legal_cuts if later_end is None else (*legal_cuts, later_end)
        conflicts.append(
            BoundaryConflict(
                BoundaryConflictKind.SOURCE_END, source.stop, terminal, alternatives
            )
        )
    if conflicts:
        return PassagePlanPreview(source, pins, legal_cuts, (), tuple(conflicts))
    return PassagePlanPreview(
        source, pins, legal_cuts, _partition(source, positions), ()
    )


def _partition(
    source: ScriptureRange, positions: list[int]
) -> tuple[ScriptureRange, ...]:
    ends = (source.start, *positions, source.stop)
    return tuple(
        ScriptureRange(source.edition, start, stop) for start, stop in pairwise(ends)
    )


def _planned_song(edition: BibleEdition, span: ScriptureRange) -> PlannedSongPassage:
    final_word = edition.words[span.stop - 1]
    return PlannedSongPassage(span, final_word.ending, final_word.verse_end)


def _matches_scripture_ending(
    song: PlannedSongPassage, source_start: int, words: tuple[ScriptureWord, ...]
) -> bool:
    final_word = words[song.scripture.stop - source_start - 1]
    return song.ending is final_word.ending and song.verse_end == final_word.verse_end


def _legal_ends(
    edition: BibleEdition, policy: SongBoundaryPolicy, word_indices: range
) -> Iterator[SongBoundary]:
    return (
        _boundary_at(edition.words, index + 1)
        for index in word_indices
        if policy.allows(edition.words[index])
    )


def _boundary_at(words: tuple[ScriptureWord, ...], position: int) -> SongBoundary:
    following = words[position] if position < len(words) else None
    return SongBoundary(position, words[position - 1], following)
