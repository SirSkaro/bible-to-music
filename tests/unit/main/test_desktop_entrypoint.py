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
        patch.object(desktop, "QtTakeReviewGateway") as gateway,
        patch.object(desktop, "TakeReviewWindow"),
    ):
        desktop.create_review_window(Path("reviews.sqlite"), listener=listener)

    configured_review = gateway.call_args.kwargs["listen_to_take"]
    if listener_enabled:
        listen.assert_called_once()
        assert listen.call_args.args[2] is listener
        assert configured_review is listen.return_value
    else:
        listen.assert_not_called()
        assert configured_review is None


def test_composition_uses_the_same_revision_store_for_repair_audition_and_export() -> (
    None
):
    database = Path("production/workspace.sqlite")
    with (
        patch.object(desktop, "connect"),
        patch.object(desktop, "initialize_schema"),
        patch.object(desktop, "QAudioOutput"),
        patch.object(desktop, "QMediaPlayer"),
        patch.object(desktop, "QtAudioPlayback") as playback,
        patch.object(desktop, "SqliteTakeStore") as takes,
        patch.object(desktop, "GetAuditionAudio") as audition,
        patch.object(desktop, "LocalRepairWavReader") as wav_reader,
        patch.object(desktop, "RegisterRepair") as repair,
        patch.object(desktop, "LocalWavExporter") as exporter,
        patch.object(desktop, "ExportWav") as export,
        patch.object(desktop, "QtTakeReviewGateway") as gateway,
        patch.object(desktop, "TakeReviewPresenter") as presenter,
        patch.object(desktop, "TakeReviewWindow") as window,
    ):
        desktop.create_review_window(database)

    audition.assert_called_once_with(takes.return_value)
    repair.assert_called_once_with(
        takes.return_value, takes.return_value, wav_reader.return_value
    )
    exporter.assert_called_once_with(database)
    export.assert_called_once_with(takes.return_value, exporter.return_value)
    assert gateway.call_args.kwargs["get_audition_audio"] is audition.return_value
    assert gateway.call_args.kwargs["register_repair"] is repair.return_value
    assert gateway.call_args.kwargs["export_wav"] is export.return_value
    presenter.assert_called_once_with(gateway.return_value, playback.return_value)
    window.assert_called_once_with(presenter.return_value)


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
