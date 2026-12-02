from sqlite3 import OperationalError
from unittest.mock import patch

import pytest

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
