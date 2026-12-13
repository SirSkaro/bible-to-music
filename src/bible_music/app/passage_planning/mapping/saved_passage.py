from bible_music.domain.passage_plan import PassagePlan
from bible_music.domain.scripture import ScriptureRange, ScriptureWord

from ..views import ListPassagesView, SavedPassageView, SavedSongPassageView
from .scripture import scripture_reference


def to_list_passages_view(
    plans: tuple[tuple[PassagePlan, frozenset[ScriptureRange]], ...],
) -> ListPassagesView:
    return ListPassagesView(
        tuple(to_saved_passage_view(plan, keepers) for plan, keepers in plans)
    )


def to_saved_passage_view(
    plan: PassagePlan, keepers: frozenset[ScriptureRange]
) -> SavedPassageView:
    approval = plan.approval
    if approval is None:
        raise ValueError("A saved passage plan needs approval.")
    return SavedPassageView(
        plan.plan_id,
        approval.revision,
        plan.source.edition,
        approval.reference,
        approval.scripture.translation,
        plan.source.start,
        plan.source.stop,
        tuple(
            _song_view(plan.source, song.scripture, approval.scripture.words, keepers)
            for song in approval.song_passages
        ),
    )


def _song_view(
    source: ScriptureRange,
    song: ScriptureRange,
    words: tuple[ScriptureWord, ...],
    keepers: frozenset[ScriptureRange],
) -> SavedSongPassageView:
    start, stop = song.start - source.start, song.stop - source.start
    return SavedSongPassageView(
        song.start,
        song.stop,
        song in keepers,
        scripture_reference(words, start, stop),
        " ".join(word.text for word in words[start:stop]),
    )
