from pathlib import Path
from shutil import copyfile

import pytest

from bible_music.audio_adapter.audio_files import LocalAudioFiles
from bible_music.domain.take import AudioRevisionRef

pytestmark = [pytest.mark.component, pytest.mark.q1]
SAMPLE = Path(__file__).parents[2] / "fixtures/replays/repeated-chorus"
ORIGINAL = AudioRevisionRef(
    "repeated-chorus",
    "7e050a083c9b5ba155d2826f084f0886ca7f80cb500fcb84aa2cf5b5fc483fc8",
)


def test_local_audio_resolves_only_the_wav_for_the_exact_audio_revision(
    tmp_path: Path,
) -> None:
    known_wav = tmp_path / "take.wav"
    copyfile(SAMPLE / "take.wav", known_wav)
    revision = ORIGINAL
    files = LocalAudioFiles()
    files.attach(revision, known_wav)

    assert files.find(revision) == known_wav.resolve()
    assert files.find(AudioRevisionRef("another-take", revision.revision)) is None
    assert files.find(AudioRevisionRef(revision.take_id, "another-revision")) is None

    known_wav.write_bytes(b"replacement audio")
    assert files.find(revision) is None
    known_wav.unlink()
    assert files.find(revision) is None


def test_attach_uses_the_verified_location_and_falls_back_if_it_disappears(
    tmp_path: Path,
) -> None:
    revision = ORIGINAL
    moved = tmp_path / "moved.wav"
    copyfile(SAMPLE / "take.wav", moved)
    files = LocalAudioFiles()
    original = SAMPLE / "take.wav"
    files.attach(revision, original)
    files.attach(revision, moved)

    assert files.find(revision) == moved.resolve()

    with pytest.raises(ValueError, match="does not match"):
        files.attach(revision, SAMPLE.parent / "terminal-chorus" / "take.wav")

    assert files.find(revision) == moved.resolve()
    moved.unlink()
    assert files.find(revision) == original.resolve()


def test_registered_wav_is_resolved_and_reverified_for_listening_and_playback(
    tmp_path: Path,
) -> None:
    revision = ORIGINAL
    registered = tmp_path / "registered.wav"
    original = SAMPLE / "take.wav"
    copyfile(original, registered)
    locations = {revision: str(registered)}
    files = LocalAudioFiles(locations.get)
    session_copy = tmp_path / "session-copy.wav"
    copyfile(original, session_copy)
    files.attach(revision, session_copy)
    session_copy.unlink()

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
