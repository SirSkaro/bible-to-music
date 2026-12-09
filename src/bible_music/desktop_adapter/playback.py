"""Play a WAV or seek to a review's audition window with Qt Multimedia."""

from collections.abc import Callable
from typing import Optional, Protocol

from PySide6.QtCore import QBuffer, QIODevice, QObject, QUrl, Signal
from PySide6.QtMultimedia import QAudioOutput, QMediaPlayer

from bible_music.app.take_review.views import AuditionWindowView


class AudioPlayback(Protocol):
    def play(self, wav: bytes, window: Optional[AuditionWindowView]) -> None: ...

    def stop(self) -> None: ...

    def on_error(self, report: Callable[[str], None]) -> None: ...


class QtAudioPlayback(QObject):
    failed = Signal(str)

    def __init__(self, media: QMediaPlayer, output: QAudioOutput) -> None:
        super().__init__()
        self._media = media
        self._output = output
        self._buffer: Optional[QBuffer] = None
        self._pending: Optional[AuditionWindowView] = None
        self._end_ms: Optional[int] = None
        media.setAudioOutput(output)
        media.mediaStatusChanged.connect(self._start_pending)
        media.seekableChanged.connect(self._start_pending)
        media.durationChanged.connect(self._start_pending)
        media.positionChanged.connect(self._pause_at_end)
        media.errorOccurred.connect(self._report_error)

    def play(self, wav: bytes, window: Optional[AuditionWindowView]) -> None:
        self.stop()
        buffer = QBuffer()
        buffer.setData(wav)
        buffer.open(QIODevice.OpenModeFlag.ReadOnly)
        self._buffer = buffer
        self._pending = window
        self._media.setSourceDevice(buffer, QUrl("take.wav"))
        if window is None:
            self._media.play()
        else:
            self._start_pending()

    def stop(self) -> None:
        self._pending = None
        self._end_ms = None
        self._media.stop()
        if self._buffer is not None:
            self._media.setSource(QUrl())
            self._buffer = None

    def on_error(self, report: Callable[[str], None]) -> None:
        self.failed.connect(report)

    def _start_pending(self) -> None:
        window = self._pending
        # Qt can publish seekability and duration while the audio is still loading.
        if (
            window is None
            or self._media.mediaStatus() is not QMediaPlayer.MediaStatus.LoadedMedia
            or not self._media.isSeekable()
        ):
            return
        duration = self._media.duration()
        if not duration:
            return
        self._pending = None
        if window.end_ms > duration:
            self.failed.emit("The audition window extends beyond this WAV.")
            return
        self._end_ms = window.end_ms
        self._media.setPosition(window.start_ms)
        self._media.play()

    def _pause_at_end(self, position_ms: int) -> None:
        end_ms = self._end_ms
        if end_ms is not None and position_ms >= end_ms:
            self._end_ms = None
            self._media.pause()

    def _report_error(self, error: QMediaPlayer.Error, message: str) -> None:
        self._pending = None
        self._end_ms = None
        self.failed.emit(message)
