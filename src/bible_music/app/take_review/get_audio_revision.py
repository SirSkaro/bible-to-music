from .errors import TakeReviewInputNotFound
from .mapping.take_view import to_take_view
from .ports.outbound import AudioRevisionLookup
from .queries import GetAudioRevisionQuery
from .views import TakeView


class GetAudioRevision:
    def __init__(self, lookup: AudioRevisionLookup) -> None:
        self._lookup = lookup

    def __call__(self, query: GetAudioRevisionQuery) -> TakeView:
        reference = query.audio_revision
        try:
            take, arrangement = self._lookup.load(reference)
        except KeyError:
            raise TakeReviewInputNotFound(
                f"Audio revision {reference.revision!r} was not found for take {reference.take_id!r}."
            ) from None
        return to_take_view(
            take,
            arrangement,
            take.audio_revision(reference),
            self._lookup.generation_for_take(reference.take_id),
        )
