from dataclasses import dataclass
from enum import Enum, auto

from .arrangement import ArrangementRevision
from .finalist_list import KeeperSelection
from .take import AudioRevisionRef


@dataclass(frozen=True)
class DeletionImpact:
    """The production data affected by a deletion."""

    take_ids: tuple[str, ...]
    audio_revisions: tuple[AudioRevisionRef, ...]
    removed_arrangements: tuple[ArrangementRevision, ...]
    retained_arrangements: tuple[ArrangementRevision, ...]
    blind_review_ids: tuple[str, ...]
    rubric_review_ids: tuple[str, ...]
    finalist_list_ids: tuple[str, ...]
    encoded_recording_bytes_to_remove: int
    objective_ids: tuple[str, ...] = ()


class SongPassageRetention(Enum):
    KEEPER_TAKE = auto()
    SAVED_FINALIST_TAKES = auto()

    def retained_take_ids(self, saved: KeeperSelection) -> tuple[str, ...]:
        match self:
            case SongPassageRetention.KEEPER_TAKE:
                return (saved.keeper.audio_revision.take_id,)
            case SongPassageRetention.SAVED_FINALIST_TAKES:
                return tuple(
                    finalist.audio_revision.take_id
                    for finalist in saved.shortlist.finalists
                )


@dataclass(frozen=True)
class SongPassageCleanupImpact:
    saved_selection: KeeperSelection
    retained_take_ids: tuple[str, ...]
    deletion: DeletionImpact

    @property
    def replaces_saved_shortlist(self) -> bool:
        return self.saved_selection.shortlist.list_id in self.deletion.finalist_list_ids
