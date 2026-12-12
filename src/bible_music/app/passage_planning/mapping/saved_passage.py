from bible_music.domain.passage_plan import PassagePlan
from bible_music.domain.scripture import ScriptureRange

from ..views import ListPassagesView, SavedPassageView, SavedSongPassageView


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
        plan.source.start,
        plan.source.stop,
        tuple(
            SavedSongPassageView(
                song.scripture.start, song.scripture.stop, song.scripture in keepers
            )
            for song in approval.song_passages
        ),
    )
