from pathlib import Path
from sqlite3 import OperationalError
from unittest.mock import Mock, patch

import pytest
from PySide6.QtWidgets import QApplication, QPushButton

from bible_music.main import desktop
from bible_music.replay_adapter.take_replay import ReplayFormatError
from bible_music.storage_adapter.sqlite import UnsupportedSchemaVersion

pytestmark = [pytest.mark.unit, pytest.mark.q1]


def test_desktop_entrypoint_requires_an_explicit_database(
    capsys: pytest.CaptureFixture[str],
) -> None:
    with pytest.raises(SystemExit, match=r"^2$"):
        desktop.main([])

    assert "required: --database" in capsys.readouterr().err


@pytest.mark.parametrize("live_enabled", (True, False))
def test_composition_enables_live_review_only_with_a_configured_listener(
    qt_app: QApplication, tmp_path: Path, live_enabled: bool
) -> None:
    listener = Mock() if live_enabled else None
    window = desktop.create_review_window(
        tmp_path / "reviews.sqlite", listener=listener
    )
    try:
        assert window.findChild(QPushButton, "listenToTake").isEnabled() is live_enabled
    finally:
        window.close()


@pytest.mark.parametrize(
    ("collaborator", "error", "arguments"),
    [
        (
            "TakeReplay",
            ReplayFormatError("Could not open replay."),
            ["--replay", "replay.json"],
        ),
        ("connect", OperationalError("Could not open review database."), []),
        (
            "initialize_schema",
            UnsupportedSchemaVersion("Incompatible review schema."),
            [],
        ),
    ],
)
def test_desktop_entrypoint_reports_local_startup_failure(
    capsys: pytest.CaptureFixture[str],
    collaborator: str,
    error: Exception,
    arguments: list[str],
) -> None:
    with (
        patch.object(desktop, "QApplication"),
        patch.object(desktop, "connect"),
        patch.object(desktop, collaborator, side_effect=error),
        pytest.raises(SystemExit, match=r"^2$"),
    ):
        desktop.main(["--database", "reviews.sqlite", *arguments])

    assert str(error) in capsys.readouterr().err
