import subprocess
import wave
from unittest.mock import Mock

import pytest

from bible_music.app.generation.errors import GenerationFailed, GenerationRejected
from bible_music.domain.arrangement import Arrangement, LyricPlacement, ScriptureUse
from bible_music.domain.generation_request import (
    GeneratedPerformance,
    GenerationRequest,
)
from bible_music.domain.scripture import (
    PassagePlanRevision,
    ScriptureRange,
    SongPassage,
)
from bible_music.generation_adapter.speech import SpokenPerformance, speak
from tests.fixtures.treatments import REPEATED_CHORUS

pytestmark = [pytest.mark.unit, pytest.mark.q1]


def test_voice_receives_only_the_arranged_lines_including_the_repeated_chorus() -> None:
    song = SongPassage(
        PassagePlanRevision("plan", "2"), ScriptureRange("edition", 5, 9)
    )
    chorus = ScriptureRange("edition", 5, 7)
    verse = ScriptureRange("edition", 7, 9)
    approval = Arrangement.create(
        "3",
        song,
        ("Hear", "me!", "Sing", "again."),
        (
            LyricPlacement("Chorus", "Lead", chorus),
            LyricPlacement("Verse", "Lead", verse),
            LyricPlacement("Chorus", "Lead", chorus, ScriptureUse.REPEAT),
        ),
        REPEATED_CHORUS,
    )
    voice = Mock(return_value=b"recording")
    generator = SpokenPerformance(voice)
    request = generator.prepare(approval)
    voice.assert_not_called()
    assert request == GenerationRequest(
        approval.revision,
        "macOS speech",
        "Hear me!\nSing again.\nHear me!",
        None,
        "System default voice · sequential lines · WAVE · LEI16@22050",
    )
    assert generator.performance_count() == 1
    assert generator.generate(request) == (
        GeneratedPerformance("speech", b"recording"),
    )
    voice.assert_called_once_with("Hear me!\nSing again.\nHear me!")


def test_successful_exit_without_spoken_frames_is_a_failed_performance(
    monkeypatch: pytest.MonkeyPatch,
) -> None:

    def render(command: list[str], *, input: bytes, check: bool, timeout: int) -> None:
        assert input == b"Begin\nagain today.\nBegin"
        assert check and timeout == 120
        with wave.open(command[command.index("-o") + 1], "wb") as output:
            output.setparams((1, 2, 22050, 0, "NONE", ""))
            output.writeframes(b"")

    monkeypatch.setattr(subprocess, "run", render)
    with pytest.raises(GenerationFailed, match="no audio"):
        speak("Begin\nagain today.\nBegin")


@pytest.mark.parametrize(
    ("failure", "expected"),
    [
        (FileNotFoundError(), GenerationRejected),
        (subprocess.TimeoutExpired("say", 120), GenerationFailed),
    ],
)
def test_unavailable_voice_and_failed_render_have_different_attempt_costs(
    monkeypatch: pytest.MonkeyPatch, failure: Exception, expected: type[Exception]
) -> None:
    monkeypatch.setattr(subprocess, "run", Mock(side_effect=failure))
    with pytest.raises(expected):
        speak("Begin")


def test_an_unreadable_output_is_not_a_recording(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(subprocess, "run", Mock())
    with pytest.raises(GenerationFailed, match="read"):
        speak("Begin")


def test_no_scratch_space_refuses_the_request_before_starting_speech(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    import tempfile

    process = Mock()
    monkeypatch.setattr(subprocess, "run", process)
    monkeypatch.setattr(tempfile, "mkdtemp", Mock(side_effect=OSError("Disk full")))
    with pytest.raises(GenerationRejected, match="temporary"):
        speak("Begin")
    process.assert_not_called()


def test_real_voice_boundary_returns_the_complete_wav_and_removes_the_temporary_copy(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from io import BytesIO
    from pathlib import Path

    rendered = BytesIO()
    with wave.open(rendered, "wb") as output:
        output.setparams((1, 2, 22050, 0, "NONE", ""))
        output.writeframes(b"\x01\x02")
    destinations: list[Path] = []

    def render(command: list[str], *, input: bytes, check: bool, timeout: int) -> None:
        assert command[0] == "/usr/bin/say"
        assert command[3:5] == ["--file-format=WAVE", "--data-format=LEI16@22050"]
        assert command[-2:] == ["-f", "-"]
        assert input == "Sing — again!".encode()
        target = Path(command[command.index("-o") + 1])
        target.write_bytes(rendered.getvalue())
        destinations.append(target)

    monkeypatch.setattr(subprocess, "run", render)
    assert speak("Sing — again!") == rendered.getvalue()
    assert not destinations[0].exists()
