import pytest

from bible_music.app.generation.errors import RecoveryFailed
from bible_music.generation_adapter.fal_recording import Original
from tests.fixtures.fal_http import WAV_FILE, WAV_URL

pytestmark = [pytest.mark.unit, pytest.mark.q1]


@pytest.mark.parametrize(
    "change",
    [
        {"songs": []},
        {"songs": [{}, {}]},
        {"songs": None},
        {"songs": ["invalid"]},
        {"song_id": " "},
        {"song_id": 123},
        {"song_id": "request:job-1"},
        {"song_id": "first", "songs": [{"song_id": "second"}]},
        {"songs": [{"audio": {"url": "another"}}]},
        {"audio": None},
    ],
)
def test_one_job_must_identify_one_performance(change: dict[str, object]) -> None:
    with pytest.raises(RecoveryFailed, match="result"):
        Original.from_result("job-1", {"audio": WAV_FILE} | change)


def test_the_nested_copy_can_identify_the_one_performance() -> None:
    recording = Original.from_result(
        "job-1", {"audio": WAV_FILE, "songs": [{"song_id": "one", "audio": WAV_FILE}]}
    )
    assert recording.result_id == "one"
    assert recording.download_url() == WAV_URL
    assert WAV_URL not in repr(recording)


@pytest.mark.parametrize(
    "audio",
    [
        {"content_type": "audio/mpeg", "url": WAV_URL},
        {"url": "http://v3b.fal.media/files/b/key.wav"},
        {"url": "https://v3b.fal.media.evil.test/files/b/key.wav"},
        {"url": "https://v3b.fal.media@else.test/files/b/key.wav"},
        {"url": "https://else.test@v3b.fal.media/files/b/key.wav"},
        {"url": "https://v3b.fal.media:444/files/b/key.wav"},
        {"url": "https://v3b.fal.media/files/../admin"},
        {"url": "https://v3b.fal.media/files/b/key.wav?token=secret"},
        {"url": "https://v3b.fal.media/files/b/key.wav\r\nHeader:private"},
        {"url": 42},
        {},
    ],
)
def test_an_unusable_link_preserves_identity_without_minting_a_token(
    audio: object,
) -> None:
    original = Original.from_result("job-1", {"song_id": "take", "audio": audio})
    assert original.result_id == "take"
    with pytest.raises(RecoveryFailed, match="WAV"):
        original.download_url()


@pytest.mark.parametrize("wav", [42, "url", [], {}])
def test_invalid_companion_metadata_never_falls_back_to_an_mp3(wav: object) -> None:
    original = Original.from_result(
        "job-1",
        {"audio": {"content_type": "audio/mpeg", "url": WAV_URL}, "wav_audio": wav},
    )
    with pytest.raises(RecoveryFailed, match="WAV"):
        original.download_url()
