from unittest.mock import Mock
from weakref import ref

import pytest
from PySide6.QtCore import QUrl
from PySide6.QtMultimedia import QAudioOutput, QMediaPlayer

from bible_music.app.take_review.views import AuditionWindowView, TimingPrecisionView
from bible_music.desktop_adapter.playback import QtAudioPlayback

pytestmark = [pytest.mark.unit, pytest.mark.q1]
WAV = b"verified WAV bytes"
WINDOW = AuditionWindowView(220, 1100, TimingPrecisionView.INFERRED)


@pytest.fixture
def media() -> Mock:
    player = Mock(spec_set=QMediaPlayer)
    player.isSeekable.return_value = True
    player.mediaStatus.return_value = QMediaPlayer.MediaStatus.LoadedMedia
    player.duration.return_value = 1200
    return player


def playback_for(media: Mock) -> QtAudioPlayback:
    return QtAudioPlayback(media, Mock(spec_set=QAudioOutput))


def test_full_take_plays_without_waiting_for_a_seekable_source(media: Mock) -> None:
    media.isSeekable.return_value = False
    playback = playback_for(media)

    playback.play(WAV, None)

    media.setSourceDevice.assert_called_once()
    source = media.setSourceDevice.call_args.args[0]
    assert source.isReadable()
    assert not source.isSequential()
    assert bytes(source.peek(source.size())) == WAV
    media.play.assert_called_once_with()
    media.setPosition.assert_not_called()


def test_audition_waits_for_seekability_and_duration_then_seeks(media: Mock) -> None:
    media.isSeekable.return_value = False
    media.duration.return_value = 0
    playback = playback_for(media)
    playback.play(WAV, WINDOW)
    media.play.assert_not_called()
    media.setPosition.assert_not_called()

    media.isSeekable.return_value = True
    media.seekableChanged.connect.call_args.args[0]()
    media.play.assert_not_called()

    media.duration.return_value = 1100
    media.durationChanged.connect.call_args.args[0]()
    media.setPosition.assert_called_once_with(220)
    media.play.assert_called_once_with()


def test_audition_waits_for_the_wav_to_load_even_when_already_seekable(
    media: Mock,
) -> None:
    media.mediaStatus.return_value = QMediaPlayer.MediaStatus.LoadingMedia
    playback = playback_for(media)
    playback.play(WAV, WINDOW)

    media.play.assert_not_called()
    media.setPosition.assert_not_called()

    media.mediaStatus.return_value = QMediaPlayer.MediaStatus.LoadedMedia
    media.mediaStatusChanged.connect.call_args.args[0]()
    media.setPosition.assert_called_once_with(220)
    media.play.assert_called_once_with()


@pytest.mark.parametrize("cutoff", (1100, 1120))
def test_audition_pauses_when_playback_reaches_the_end(
    media: Mock, cutoff: int
) -> None:
    playback = playback_for(media)
    playback.play(WAV, WINDOW)
    notify_position = media.positionChanged.connect.call_args.args[0]

    notify_position(1099)
    media.pause.assert_not_called()
    notify_position(cutoff)
    media.pause.assert_called_once_with()
    notify_position(cutoff + 1)
    media.pause.assert_called_once_with()


def test_stopping_pending_audition_prevents_a_late_play(media: Mock) -> None:
    media.isSeekable.return_value = False
    playback = playback_for(media)
    playback.play(WAV, WINDOW)
    playback.stop()
    media.setSource.assert_called_once_with(QUrl())

    media.isSeekable.return_value = True
    media.seekableChanged.connect.call_args.args[0]()

    media.play.assert_not_called()
    media.setPosition.assert_not_called()


def test_media_can_read_the_buffer_until_playback_detaches_it(media: Mock) -> None:
    playback = playback_for(media)
    playback.play(WAV, None)
    buffer = ref(media.setSourceDevice.call_args.args[0])
    media.reset_mock()
    assert buffer() is not None

    def detach(url: QUrl) -> None:
        source = buffer()
        assert source is not None
        assert bytes(source.peek(source.size())) == WAV

    media.setSource.side_effect = detach
    playback.stop()

    assert buffer() is None


def test_audition_reports_a_window_beyond_the_wav(media: Mock) -> None:
    media.duration.return_value = 1099
    playback = playback_for(media)
    error = Mock()
    playback.on_error(error)

    playback.play(WAV, WINDOW)

    error.assert_called_once_with("The audition window extends beyond this WAV.")
    media.play.assert_not_called()


def test_media_error_cancels_pending_playback_and_reaches_the_producer(
    media: Mock,
) -> None:
    media.isSeekable.return_value = False
    playback = playback_for(media)
    report = Mock()
    playback.on_error(report)
    playback.play(WAV, WINDOW)

    media.errorOccurred.connect.call_args.args[0](
        QMediaPlayer.Error.FormatError, "Could not decode WAV."
    )
    media.isSeekable.return_value = True
    media.seekableChanged.connect.call_args.args[0]()

    report.assert_called_once_with("Could not decode WAV.")
    media.play.assert_not_called()
