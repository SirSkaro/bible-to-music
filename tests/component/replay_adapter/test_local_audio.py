import json
from pathlib import Path
from shutil import copytree

import pytest

from bible_music.replay_adapter.take_replay import TakeReplay

pytestmark = [pytest.mark.component, pytest.mark.q1]
SAMPLE = Path(__file__).parents[2] / "functional/main/replays/repeated-chorus"


def test_replay_resolves_only_the_wav_for_the_exact_audio_revision(
    tmp_path: Path,
) -> None:
    bundle = copytree(SAMPLE, tmp_path / "bundle")
    manifest = bundle / "replay.json"
    replay = TakeReplay(manifest)
    audio = json.loads(manifest.read_text(encoding="utf-8"))["audio"]
    known_wav = bundle / "take.wav"

    assert replay.audio_file(audio["take_id"], audio["revision"]) == known_wav.resolve()
    assert replay.audio_file("another-take", audio["revision"]) is None
    assert replay.audio_file(audio["take_id"], "another-revision") is None

    known_wav.write_bytes(b"replacement audio")
    assert replay.audio_file(audio["take_id"], audio["revision"]) is None
    known_wav.unlink()
    assert replay.audio_file(audio["take_id"], audio["revision"]) is None
