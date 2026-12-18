from hashlib import sha256

from .commands import RegisterRepairCommand
from .errors import TakeReviewInputNotFound
from .mapping.take_view import to_take_view
from .ports.outbound import AudioRevisionLookup, RepairWavReader, TakeRepairWriter
from .views import TakeView


class RegisterRepair:
    def __init__(
        self,
        lookup: AudioRevisionLookup,
        writer: TakeRepairWriter,
        wavs: RepairWavReader,
    ) -> None:
        self._lookup = lookup
        self._writer = writer
        self._wavs = wavs

    def __call__(self, command: RegisterRepairCommand) -> TakeView:
        parent = command.parent
        try:
            take, arrangement = self._lookup.load(parent)
        except KeyError:
            raise TakeReviewInputNotFound(
                f"Parent audio revision {parent.revision!r} was not found for take {parent.take_id!r}."
            ) from None
        wav, duration_ms = self._wavs.read(command.source)
        repaired = take.record_repair(
            parent, sha256(wav).hexdigest(), duration_ms, command.join_cues_ms
        )
        revision = repaired.revisions[-1]
        generation = self._lookup.generation_for_take(parent.take_id)
        self._writer.record_repair(revision, wav)
        return to_take_view(repaired, arrangement, revision, generation)
