from bible_music.domain.take import Take

from ..views import ImportedTakeView


def to_imported_take_view(take: Take) -> ImportedTakeView:
    return ImportedTakeView(
        take.original_audio.take_id,
        take.original_audio.revision,
        take.arrangement_revision.arrangement_id,
        take.arrangement_revision.revision,
    )
