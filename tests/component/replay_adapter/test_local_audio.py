import json
from pathlib import Path
from shutil import copyfile, copytree

import pytest

from bible_music.domain.take import AudioRevisionRef
from bible_music.replay_adapter.audio_files import LocalAudioFiles

pytestmark = [pytest.mark.component, pytest.mark.q1]
SAMPLE = Path(__file__).parents[2] / "fixtures/replays/repeated-chorus"


def test_local_audio_resolves_only_the_wav_for_the_exact_audio_revision(
    tmp_path: Path,
) -> None:
    bundle = copytree(SAMPLE, tmp_path / "bundle")
    manifest = bundle / "replay.json"
    audio = json.loads(manifest.read_text(encoding="utf-8"))["audio"]
    known_wav = bundle / "take.wav"
    revision = AudioRevisionRef(audio["take_id"], audio["revision"])
    files = LocalAudioFiles()
    files.remember(revision, known_wav)

    assert files.find(revision) == known_wav
    assert files.find(AudioRevisionRef("another-take", revision.revision)) is None
    assert files.find(AudioRevisionRef(revision.take_id, "another-revision")) is None

    known_wav.write_bytes(b"replacement audio")
    assert files.find(revision) is None
    known_wav.unlink()
    assert files.find(revision) is None


def test_attach_uses_the_verified_location_and_falls_back_if_it_disappears(
    tmp_path: Path,
) -> None:
    audio = json.loads((SAMPLE / "replay.json").read_text(encoding="utf-8"))["audio"]
    revision = AudioRevisionRef(audio["take_id"], audio["revision"])
    moved = tmp_path / "moved.wav"
    copyfile(SAMPLE / "take.wav", moved)
    files = LocalAudioFiles()
    files.remember(revision, SAMPLE / "take.wav")
    files.attach(revision, moved)

    assert files.find(revision) == moved.resolve()

    with pytest.raises(ValueError, match="does not match"):
        files.attach(revision, SAMPLE.parent / "terminal-chorus" / "take.wav")

    assert files.find(revision) == moved.resolve()
    moved.unlink()
    assert files.find(revision) == SAMPLE / "take.wav"


def test_registered_wav_is_resolved_and_reverified_for_listening_and_playback(
    tmp_path: Path,
) -> None:
    revision = AudioRevisionRef(
        "registered",
        "7e050a083c9b5ba155d2826f084f0886ca7f80cb500fcb84aa2cf5b5fc483fc8",
    )
    registered = tmp_path / "registered.wav"
    original = SAMPLE / "take.wav"
    copyfile(original, registered)
    locations = {revision: str(registered)}
    files = LocalAudioFiles(locations.get)
    files.remember(revision, tmp_path / "missing-session-copy.wav")

    assert files.find(revision) == registered
    assert files.read_audio(revision) == original.read_bytes()

    registered.write_bytes(b"replacement")
    assert files.find(revision) is None
    with pytest.raises(ValueError, match="WAV unavailable"):
        files.read_audio(revision)

    files.attach(revision, original)
    assert files.find(revision) == original.resolve()
    assert files.read_audio(revision) == original.read_bytes()


def test_unknown_audio_revision_has_no_registered_location() -> None:
    locations: dict[AudioRevisionRef, str] = {}
    files = LocalAudioFiles(locations.get)
    unknown = AudioRevisionRef("missing", "revision")

    assert files.find(unknown) is None
    with pytest.raises(ValueError, match="WAV unavailable"):
        files.read_audio(unknown)
