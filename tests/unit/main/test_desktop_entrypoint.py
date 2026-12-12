from pathlib import Path
from sqlite3 import OperationalError
from unittest.mock import Mock, patch

import pytest

from bible_music.app.passage_planning.views import ScriptureRangeView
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


def test_desktop_entrypoint_opens_passages_for_the_selected_workspace() -> None:
    with (
        patch.object(desktop, "QApplication") as application,
        patch.object(desktop, "create_workspace_window") as workspace,
    ):
        application.return_value.exec.return_value = 0
        assert desktop.main(["--database", "work.sqlite"]) == 0

    assert workspace.call_args.args == (Path("work.sqlite"),)
    workspace.return_value.show.assert_called_once_with()


def test_opening_a_saved_passage_can_label_ranges_without_the_original_edition() -> (
    None
):
    with (
        patch.object(desktop, "connect"),
        patch.object(desktop, "initialize_schema"),
        patch.object(desktop, "PassagePlanner"),
        patch.object(desktop, "SqliteRecordingStorage") as storage,
        patch.object(desktop, "LocalWorkspaceDiskSpace") as disk,
        patch.object(desktop, "GetRecordingStorage") as get_storage,
        patch.object(desktop, "SetRecordingLimit") as set_limit,
        patch.object(desktop, "PassagesWindow") as window,
    ):
        desktop.create_workspace_window(Path("work.sqlite"))

    range_label = window.call_args.args[-1]
    assert range_label(ScriptureRangeView("legacy", 20, 32)) == "Words 21–32"
    assert range_label(ScriptureRangeView("legacy", 21, 32)) == "Words 22–32"
    disk.assert_called_once_with(Path("work.sqlite"))
    get_storage.assert_called_once_with(storage.return_value, disk.return_value)
    set_limit.assert_called_once_with(storage.return_value, disk.return_value)
    assert window.call_args.kwargs["recording_storage"] is get_storage.return_value
    assert window.call_args.kwargs["set_recording_limit"] is set_limit.return_value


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
        patch.object(desktop, "QAudioOutput") as output,
        patch.object(desktop, "QMediaPlayer") as media,
        patch.object(desktop, "QtAudioPlayback") as playback,
        patch.object(desktop, "SqliteTakeStore") as takes,
        patch.object(desktop, "SqliteRecordingStorage") as storage,
        patch.object(desktop, "GetAuditionAudio") as audition,
        patch.object(desktop, "LocalWavReader") as wav_reader,
        patch.object(desktop, "RegisterTake") as register_take,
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
    register_take.assert_called_once_with(
        storage.return_value,
        takes.return_value,
        takes.return_value,
        wav_reader.return_value,
    )
    exporter.assert_called_once_with(database)
    export.assert_called_once_with(takes.return_value, exporter.return_value)
    assert gateway.call_args.kwargs["get_audition_audio"] is audition.return_value
    assert gateway.call_args.kwargs["register_repair"] is repair.return_value
    assert gateway.call_args.kwargs["register_take"] is register_take.return_value
    assert gateway.call_args.kwargs["export_wav"] is export.return_value
    presenter.assert_called_once_with(gateway.return_value, playback.return_value)
    window.assert_called_once_with(presenter.return_value)
    window.return_value.restrict_to_catalog.assert_not_called()
    gateway.return_value.setParent.assert_called_once_with(window.return_value)
    playback.return_value.setParent.assert_called_once_with(window.return_value)
    media.return_value.setParent.assert_called_once_with(playback.return_value)
    output.return_value.setParent.assert_called_once_with(media.return_value)


def test_composition_shares_keeper_storage_and_the_verified_export_path() -> None:
    database = Path("production/workspace.sqlite")
    with (
        patch.object(desktop, "connect") as connect,
        patch.object(desktop, "initialize_schema"),
        patch.object(desktop, "QAudioOutput"),
        patch.object(desktop, "QMediaPlayer"),
        patch.object(desktop, "QtAudioPlayback"),
        patch.object(desktop, "SqliteTakeStore") as takes,
        patch.object(desktop, "SqliteTakeReviewStore") as blind,
        patch.object(desktop, "SqliteFinalistStore") as finalists,
        patch.object(desktop, "RecordRubricReview") as record,
        patch.object(desktop, "GetKeeperSelection") as read,
        patch.object(desktop, "GetFinalists") as compare,
        patch.object(desktop, "ChooseKeeper") as choose,
        patch.object(desktop, "ExportKeeper") as export_keeper,
        patch.object(desktop, "ExportWav") as export_wav,
        patch.object(desktop, "QtTakeReviewGateway") as gateway,
        patch.object(desktop, "TakeReviewWindow"),
    ):
        desktop.create_review_window(database)

    connect.assert_called_once_with(database)
    record.assert_called_once_with(
        takes.return_value, blind.return_value, finalists.return_value
    )
    read.assert_called_once_with(
        takes.return_value, finalists.return_value, finalists.return_value
    )
    compare.assert_called_once_with(takes.return_value, finalists.return_value)
    choose.assert_called_once_with(
        takes.return_value, finalists.return_value, finalists.return_value
    )
    export_keeper.assert_called_once_with(
        takes.return_value, finalists.return_value, export_wav.return_value
    )
    assert gateway.call_args.kwargs["keepers"] == desktop.Keepers(
        record_rubric_review=record.return_value,
        get_keeper_selection=read.return_value,
        get_finalists=compare.return_value,
        choose_keeper=choose.return_value,
        export_keeper=export_keeper.return_value,
    )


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
