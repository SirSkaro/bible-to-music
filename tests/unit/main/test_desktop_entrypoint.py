from pathlib import Path
from sqlite3 import OperationalError
from unittest.mock import Mock, patch

import pytest

from bible_music.main import desktop
from bible_music.storage_adapter.sqlite import UnsupportedSchemaVersion

pytestmark = [pytest.mark.unit, pytest.mark.q1]


def test_desktop_entrypoint_requires_an_explicit_database(
    capsys: pytest.CaptureFixture[str],
) -> None:
    with pytest.raises(SystemExit, match=r"^2$"):
        desktop.main([])

    assert "required: --database" in capsys.readouterr().err


def test_desktop_entrypoint_rejects_the_retired_replay_option(
    capsys: pytest.CaptureFixture[str],
) -> None:
    with (
        patch.object(desktop, "QApplication"),
        patch.object(desktop, "create_review_window"),
        pytest.raises(SystemExit, match=r"^2$"),
    ):
        desktop.main(["--database", "reviews.sqlite", "--replay", "replay.json"])

    assert "unrecognized arguments: --replay" in capsys.readouterr().err


@pytest.mark.parametrize("listener_enabled", [True, False])
def test_composition_supplies_the_review_command_when_a_listener_is_configured(
    listener_enabled: bool,
) -> None:
    listener = Mock() if listener_enabled else None
    with (
        patch.object(desktop, "connect"),
        patch.object(desktop, "initialize_schema"),
        patch.object(desktop, "QAudioOutput"),
        patch.object(desktop, "QMediaPlayer"),
        patch.object(desktop, "QtAudioPlayback"),
        patch.object(desktop, "ListenToTake") as listen,
        patch.object(desktop, "TakeReviewWindow") as window,
    ):
        desktop.create_review_window(Path("reviews.sqlite"), listener=listener)

    configured_review = window.call_args.args[-1]
    if listener_enabled:
        listen.assert_called_once()
        assert listen.call_args.args[2] is listener
        assert configured_review is listen.return_value
    else:
        listen.assert_not_called()
        assert configured_review is None


def test_composition_uses_the_database_folder_as_the_audio_workspace() -> None:
    database = Path("production/workspace.sqlite")
    with (
        patch.object(desktop, "connect"),
        patch.object(desktop, "initialize_schema"),
        patch.object(desktop, "QAudioOutput"),
        patch.object(desktop, "QMediaPlayer"),
        patch.object(desktop, "QtAudioPlayback"),
        patch.object(desktop, "LocalAudioFiles") as files,
        patch.object(desktop, "TakeReviewWindow") as window,
    ):
        desktop.create_review_window(database)

    assert files.call_args.kwargs["workspace"] == database.parent
    assert window.call_args.args[2] is files.return_value


@pytest.mark.parametrize(
    ("collaborator", "error"),
    [
        ("connect", OperationalError("Could not open review database.")),
        (
            "initialize_schema",
            UnsupportedSchemaVersion("Incompatible review schema."),
        ),
    ],
)
def test_desktop_entrypoint_reports_local_startup_failure(
    capsys: pytest.CaptureFixture[str],
    collaborator: str,
    error: Exception,
) -> None:
    with (
        patch.object(desktop, "QApplication"),
        patch.object(desktop, "connect"),
        patch.object(desktop, collaborator, side_effect=error),
        pytest.raises(SystemExit, match=r"^2$"),
    ):
        desktop.main(["--database", "reviews.sqlite"])

    assert str(error) in capsys.readouterr().err
