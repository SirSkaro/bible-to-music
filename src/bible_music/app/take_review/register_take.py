from hashlib import sha256

from bible_music.domain.take import Take

from .commands import RegisterTakeCommand
from .errors import RecordingLimitReached, TakeReviewInputNotFound
from .mapping.take_view import to_take_view
from .ports.outbound import (
    ArrangementLookup,
    RecordingStorageReader,
    TakeWriter,
    WavReader,
)
from .views import TakeView


class RegisterTake:
    def __init__(
        self,
        storage: RecordingStorageReader,
        arrangements: ArrangementLookup,
        writer: TakeWriter,
        wavs: WavReader,
    ) -> None:
        self._storage = storage
        self._arrangements = arrangements
        self._writer = writer
        self._wavs = wavs

    def __call__(self, command: RegisterTakeCommand) -> TakeView:
        storage = self._storage.read_recording_storage()
        if not storage.admits_new_take:
            raise RecordingLimitReached(
                f"Workspace recording limit reached. {storage.used_bytes:,} bytes used "
                f"of {storage.limit.bytes:,}."
            )
        revision = command.arrangement
        try:
            arrangement = self._arrangements.find_arrangement(revision)
        except KeyError:
            raise TakeReviewInputNotFound(
                f"Arrangement {revision.arrangement_id!r} revision {revision.revision!r} "
                "was not found."
            ) from None
        wav, _ = self._wavs.read(command.source)
        take = Take.create(arrangement.revision, sha256(wav).hexdigest())
        self._writer.register_take(take, wav)
        return to_take_view(take, arrangement)
