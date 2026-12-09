from .ports.outbound import VerifiedTakeAudio
from .queries import GetAuditionAudioQuery
from .views import AuditionAudioView


class GetAuditionAudio:
    def __init__(self, audio: VerifiedTakeAudio) -> None:
        self._audio = audio

    def __call__(self, query: GetAuditionAudioQuery) -> AuditionAudioView:
        revision = query.audio_revision
        wav = self._audio.read_audio(revision)
        return AuditionAudioView(revision.take_id, revision.revision, wav)
