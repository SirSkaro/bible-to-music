import pytest

from bible_music.storage_adapter.wavpack import WavPackError, restore_wav

pytestmark = [pytest.mark.component, pytest.mark.q1]


def test_restore_reports_a_decoder_failure() -> None:
    with pytest.raises(WavPackError, match="wvunpack failed"):
        restore_wav(b"not a WavPack stream")
