from collections.abc import Iterator
from dataclasses import FrozenInstanceError, replace
from decimal import Decimal
from pathlib import Path
from sqlite3 import OperationalError
from unittest.mock import Mock, patch

import pytest

from bible_music.app.settings.commands import SelectGeneratorCommand
from bible_music.app.settings.queries import InspectPreferencesQuery
from bible_music.domain.generation_request import GeneratorIdentity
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


def test_workspace_uses_the_selected_database_for_recording_usage_and_limits() -> None:
    with (
        patch.object(desktop, "connect"),
        patch.object(desktop, "initialize_schema"),
        patch.object(desktop, "PassagePlanner"),
        patch.object(desktop, "QtPassageGateway"),
        patch.object(desktop, "SqliteRecordingStorage") as storage,
        patch.object(desktop, "LocalWorkspaceDiskSpace") as disk,
        patch.object(desktop, "GetRecordingStorage") as get_storage,
        patch.object(desktop, "SetRecordingLimit") as set_limit,
        patch.object(desktop, "QtArrangementGateway"),
        patch.object(desktop, "PassagesWindow") as window,
    ):
        desktop.create_workspace_window(Path("work.sqlite"))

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
    presenter.assert_called_once_with(
        gateway.return_value, playback.return_value, keeper_gateway=gateway.return_value
    )
    window.assert_called_once_with(presenter.return_value)
    window.return_value.restrict_to_catalog.assert_not_called()
    gateway.return_value.setParent.assert_called_once_with(window.return_value)
    playback.return_value.setParent.assert_called_once_with(window.return_value)
    media.return_value.setParent.assert_called_once_with(playback.return_value)
    output.return_value.setParent.assert_called_once_with(media.return_value)


def test_composition_wires_rubric_reviews_and_finalist_lists_to_their_own_ports() -> (
    None
):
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
        patch.object(desktop, "SqliteRubricReviewStore") as reviews,
        patch.object(desktop, "SqliteProductionDeletion") as deletion,
        patch.object(desktop, "RecordRubricReview") as record,
        patch.object(desktop, "GetKeeperSelection") as read,
        patch.object(desktop, "GetFinalists") as compare,
        patch.object(desktop, "ChooseKeeper") as choose,
        patch.object(desktop, "ExportKeeper") as export_keeper,
        patch.object(desktop, "PreviewSongPassageCleanup") as preview_cleanup,
        patch.object(desktop, "CleanUpSongPassage") as clean_up,
        patch.object(desktop, "ExportWav") as export_wav,
        patch.object(desktop, "QtTakeReviewGateway") as gateway,
        patch.object(desktop, "TakeReviewWindow"),
    ):
        desktop.create_review_window(database)

    connect.assert_called_once_with(database)
    record.assert_called_once_with(
        takes.return_value, blind.return_value, reviews.return_value
    )
    read.assert_called_once_with(reviews.return_value, finalists.return_value)
    compare.assert_called_once_with(reviews.return_value)
    choose.assert_called_once_with(reviews.return_value, finalists.return_value)
    export_keeper.assert_called_once_with(
        finalists.return_value, export_wav.return_value
    )
    preview_cleanup.assert_called_once_with(deletion.return_value)
    clean_up.assert_called_once_with(deletion.return_value)
    assert gateway.call_args.kwargs["keepers"] == desktop.Keepers(
        record_rubric_review=record.return_value,
        get_keeper_selection=read.return_value,
        get_finalists=compare.return_value,
        choose_keeper=choose.return_value,
        export_keeper=export_keeper.return_value,
        preview_cleanup=preview_cleanup.return_value,
        clean_up=clean_up.return_value,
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


@pytest.fixture
def workspace() -> Iterator[tuple[Mock, Mock]]:
    with (
        patch.object(desktop, "connect"),
        patch.object(desktop, "initialize_schema"),
        patch.object(desktop, "PassagePlanner"),
        patch.object(desktop, "QtPassageGateway"),
        patch.object(desktop, "SqlitePreferences") as preferences,
        patch.object(desktop, "system_keyring") as keychain,
        patch.object(desktop, "ResumeGeneration") as resume,
        patch.object(desktop, "QtArrangementGateway"),
        patch.object(desktop, "PassagesWindow") as window,
    ):
        preferences.return_value.preferred_generator.return_value = None
        yield window, resume
        keychain.assert_not_called()


def test_the_workspace_can_switch_generators_without_opening_the_keychain(
    workspace: tuple[Mock, Mock],
) -> None:
    window, resume = workspace
    desktop.create_workspace_window(Path("work.sqlite"))
    actions = window.call_args.kwargs["settings"]
    speech, mureka, wavespeed = actions.inspect(InspectPreferencesQuery()).choices
    assert speech.label == "macOS speech" and speech.selected
    assert (mureka.provider, mureka.engine, mureka.model, mureka.label) == (
        "mureka",
        "song",
        "mureka-o2",
        "Mureka · O2",
    )
    assert wavespeed.label == "WaveSpeed · Mureka O2" and not wavespeed.selected
    assert window.call_args.kwargs["recovery"] is not None
    direct, hosted = actions.keys
    assert direct.label == "Mureka" and "Preview only" in direct.notice
    assert hosted.label == "WaveSpeed" and "paid generation" in hosted.notice
    assert "recording link" in hosted.notice and "automatically" in hosted.notice
    actions.select(
        SelectGeneratorCommand(GeneratorIdentity("mureka", "song", "mureka-o2"))
    )
    recovery = resume.call_args.args[1]
    assert {identity.provider for identity in recovery} == {"apple", "wavespeed"}


def test_without_wavespeed_no_hosted_key_or_automatic_reads_are_offered(
    workspace: tuple[Mock, Mock],
) -> None:
    window, resume = workspace
    desktop.create_workspace_window(Path("offline.sqlite"), install_wavespeed=None)
    assert window.call_args.kwargs["recovery"] is None
    actions = window.call_args.kwargs["settings"]
    assert [key.label for key in actions.keys] == ["Mureka"]
    assert {identity.provider for identity in resume.call_args.args[1]} == {"apple"}


def test_injected_services_recover_their_own_work_with_fresh_clients(
    workspace: tuple[Mock, Mock],
) -> None:
    window, resume = workspace
    mureka_service = Mock()
    fal_service = Mock()
    wavespeed_service = Mock()
    desktop.create_workspace_window(
        Path("studio.sqlite"),
        mureka_service=mureka_service,
        fal_service=fal_service,
        install_wavespeed=lambda _: wavespeed_service,
    )
    studio = window.call_args.kwargs["settings"]
    assert "Preview only" not in studio.keys[0].notice
    *_, fal, wavespeed = studio.inspect(InspectPreferencesQuery()).choices
    assert (fal.provider, fal.model, fal.label) == (
        "fal",
        "mureka-o2",
        "fal · Mureka O2",
    )
    assert (wavespeed.provider, wavespeed.model, wavespeed.label) == (
        "wavespeed",
        "mureka-o2",
        "WaveSpeed · Mureka O2",
    )
    recovery = resume.call_args.args[1]
    assert {identity.provider for identity in recovery} == {
        "apple",
        "mureka",
        "fal",
        "wavespeed",
    }
    for identity, open_recovery in recovery.items():
        assert open_recovery().identity() == identity
        if identity.provider != "apple":
            assert open_recovery() is not open_recovery()
    assert not mureka_service.mock_calls
    assert not wavespeed_service.mock_calls
    assert not fal_service.mock_calls


@pytest.mark.parametrize(
    ("collaborator", "reason"),
    [("WaveSpeedSubmission", "submitter"), ("WaveSpeedRecovery", "recovery")],
)
def test_miswired_services_fail_before_accessing_keys_or_providers(
    workspace: tuple[Mock, Mock],
    collaborator: str,
    reason: str,
) -> None:
    window, _ = workspace
    service = Mock()
    with patch.object(desktop, collaborator) as wrong_provider:
        wrong_provider.return_value.identity.return_value = GeneratorIdentity(
            "fal", "song", "mureka-o2"
        )
        with pytest.raises(ValueError, match=reason):
            desktop.create_workspace_window(
                Path("work.sqlite"), install_wavespeed=lambda _: service
            )
    window.assert_not_called()
    assert not service.mock_calls


@pytest.mark.parametrize(
    ("kind", "recovery", "legal"),
    [
        ("free", "absent", False),
        ("free", "matching", True),
        ("free", "different", False),
        ("preview", "absent", True),
        ("preview", "matching", True),
        ("preview", "different", False),
        ("quoted", "absent", False),
        ("quoted", "matching", True),
        ("quoted", "different", False),
    ],
)
def test_only_a_preview_can_omit_recovery_and_any_recovery_must_match(
    kind: str, recovery: str, legal: bool
) -> None:
    identity = GeneratorIdentity("studio", "song")
    preparation, submitter = Mock(), Mock()
    preparation.identity.return_value = submitter.identity.return_value = identity
    option = {
        "free": desktop.FreeGenerator(preparation),
        "preview": desktop.PreviewedGenerator(preparation),
        "quoted": desktop.PreviewedGenerator(preparation, submitter),
    }[kind]
    recover = None
    if recovery != "absent":
        recover = Mock()
        recover.return_value.identity.return_value = (
            replace(identity)
            if recovery == "matching"
            else replace(identity, provider="other")
        )

    if legal:
        installed = desktop.InstalledGenerator("Studio", option, recover)
        assert installed.recover is recover
        assert installed.option.identity == identity
    else:
        with pytest.raises(ValueError, match="recovery"):
            desktop.InstalledGenerator("Studio", option, recover)


def test_preview_cannot_replace_the_default_generator_under_a_different_label(
    workspace: tuple[Mock, Mock],
) -> None:
    window, _ = workspace
    with patch.object(desktop, "MurekaPreparation") as preview:
        preview.return_value.identity.return_value = GeneratorIdentity(
            "apple", "macOS speech"
        )
        with pytest.raises(ValueError, match="Duplicate generator"):
            desktop.create_workspace_window(Path("work.sqlite"))
    window.assert_not_called()


def test_a_checked_installation_cannot_lose_its_recovery_factory() -> None:
    speech = desktop.SpokenPerformance(Mock())
    installed = desktop.InstalledGenerator(
        "Speech", desktop.FreeGenerator(speech), lambda: speech
    )
    with pytest.raises(FrozenInstanceError):
        installed.recover = None


@pytest.mark.parametrize("reads", [None, Decimal("0.01"), Decimal("0.00")])
def test_only_a_service_with_free_reads_can_start_workspace_observation(
    workspace: tuple[Mock, Mock],
    reads: Decimal | None,
) -> None:
    window, _ = workspace
    service = Mock(reads_usd=reads)
    with patch.object(desktop, "WorkspaceRecovery") as observe:
        desktop.create_workspace_window(
            Path("studio.sqlite"), install_wavespeed=lambda _: service
        )
    if reads == 0:
        assert window.call_args.kwargs["recovery"] is observe.return_value
    else:
        observe.assert_not_called()
        assert window.call_args.kwargs["recovery"] is None
    service.session.assert_not_called()


@pytest.mark.parametrize("configured", [False, True])
def test_submission_and_recovery_wake_the_same_local_listener_after_each_commit(
    workspace: tuple[Mock, Mock], configured: bool
) -> None:
    window, resume = workspace
    listener = Mock() if configured else None
    with (
        patch.object(desktop, "SqliteTakeStore") as takes,
        patch.object(desktop, "SqliteTakeReviewStore") as evidence,
        patch.object(desktop, "GenerateTakes") as generate,
        patch.object(desktop, "ListPendingReviews") as pending,
        patch.object(desktop, "ResumeAutomaticReview") as review,
        patch.object(desktop, "WorkspaceReviews") as background,
    ):
        desktop.create_workspace_window(Path("work.sqlite"), listener=listener)
    pending.assert_called_once_with(evidence.return_value)
    if configured:
        review.assert_called_once_with(
            takes.return_value, takes.return_value, listener, evidence.return_value
        )
    else:
        review.assert_not_called()
    background.assert_called_once_with(
        pending.return_value, review.return_value if configured else None
    )
    assert window.call_args.kwargs["reviews"] is background.return_value
    registration = generate.call_args.args[-1]
    assert resume.call_args.args[-1] is registration
    notify = background.return_value.registered.emit
    takes.return_value.register_generated_take.side_effect = [
        ValueError("Rolled back"),
        "saved",
    ]
    take, performance = Mock(), Mock()
    with pytest.raises(ValueError, match="Rolled back"):
        registration.register_generated_take("run", "operation", take, performance)
    notify.assert_not_called()
    assert (
        registration.register_generated_take("run", "operation", take, performance)
        == "saved"
    )
    takes.return_value.register_generated_take.assert_called_with(
        "run", "operation", take, performance
    )
    notify.assert_called_once_with()
