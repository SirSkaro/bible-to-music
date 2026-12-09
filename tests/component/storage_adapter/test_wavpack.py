import pytest

from bible_music.storage_adapter.audio_codec import AudioCodecError
from bible_music.storage_adapter.wavpack import WavPackCodec

pytestmark = [pytest.mark.component, pytest.mark.q1]


def test_restore_reports_a_decoder_failure() -> None:
    with pytest.raises(AudioCodecError, match="wvunpack failed"):
        WavPackCodec().decode(b"not a WavPack stream")
