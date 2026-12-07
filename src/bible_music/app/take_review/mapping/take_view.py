from bible_music.domain.take import Take

from ..views import TakeView


def to_take_view(take: Take) -> TakeView:
    return TakeView(
        take.original_audio.take_id,
        take.original_audio.revision,
        take.arrangement_revision.arrangement_id,
        take.arrangement_revision.revision,
    )
