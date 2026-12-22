"""One synthetic O2 request, exercised through the real adapter and a local key double."""

from collections.abc import Iterator
from contextlib import contextmanager
from functools import partial
from threading import Event, get_ident

from bible_music.app.settings.credentials import SupplyKey
from bible_music.credential_adapter.credentials import SystemCredentials
from bible_music.generation_adapter.fal_http import FalService

from .fal_http import WAV_FILE, FalExchanges

SONG = {
    "model": "mureka-o2",
    "lyrics": "[Verse]\nBegin again today.",
    "prompt": "Muted brass",
    "gender": "female",
    "output_format": "wav",
}


class HeldReply:
    def __init__(self) -> None:
        self._caller = get_ident()
        self._requested = Event()
        self._released = Event()

    def pause(self) -> None:
        assert get_ident() != self._caller, "Provider exchange blocked the desktop"
        self._requested.set()
        assert self._released.wait(15), "Desktop did not release the reply"

    def wait_for_request(self) -> None:
        assert self._requested.wait(2), "Provider did not receive the request"

    def release(self) -> None:
        self._released.set()


class FalStudio:
    def __init__(self, credentials: SystemCredentials) -> None:
        credentials.save_key("fal", "test-key")
        self._traffic = FalExchanges()
        self.service = FalService(
            self._traffic,
            partial(SupplyKey, credentials, "fal"),
            reads_usd="0",
            identify={"studio": "owner-1"}.get,
        )

    def incomplete_estimate(self) -> None:
        self._traffic.estimate(SONG, "0", reply={"status": "incomplete"})

    def estimate(self, price: str) -> None:
        self._traffic.estimate(SONG, price)

    def accept(self, price: str) -> None:
        self.estimate(price)
        self._traffic.account()
        self._traffic.submit(SONG)

    @contextmanager
    def lose_submission_reply(self) -> Iterator[HeldReply]:
        reply = HeldReply()
        self.estimate("0.045")
        self._traffic.account()
        self._traffic.submit(SONG, reply=TimeoutError(), before_reply=reply.pause)
        try:
            yield reply
        finally:
            reply.release()

    @contextmanager
    def interrupt_download(self) -> Iterator[HeldReply]:
        reply = HeldReply()
        self._traffic.completed({"song_id": "one", "audio": WAV_FILE})
        self._traffic.download(
            b"RIFF",
            token="original-token",
            declared_length=512,
            before_reply=reply.pause,
        )
        try:
            yield reply
        finally:
            reply.release()

    def deliver(self, audio: bytes) -> None:
        self._traffic.completed({"song_id": "one", "audio": WAV_FILE})
        self._traffic.download(audio)

    def complete(self) -> None:
        self._traffic.complete()
