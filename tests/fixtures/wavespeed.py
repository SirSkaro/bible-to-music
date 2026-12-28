"""Controlled WaveSpeed exchanges for the desktop, using sanitized O2 observations."""

from collections.abc import Iterator
from contextlib import contextmanager
from decimal import Decimal
from functools import partial
from threading import Event, get_ident

from bible_music.app.settings.credentials import SupplyKey
from bible_music.credential_adapter.credentials import SystemCredentials
from bible_music.generation_adapter.wavespeed_http import WaveSpeedService

from .wavespeed_http import WaveSpeedExchanges, capture


class HeldReply:
    def __init__(self) -> None:
        self._caller = get_ident()
        self._requested = Event()
        self._released = Event()

    def pause(self) -> None:
        assert get_ident() != self._caller, "Provider exchange blocked the desktop"
        self._requested.set()
        assert self._released.wait(15), "Desktop did not release the reply"

    def requested(self) -> bool:
        return self._requested.is_set()

    def wait_for_request(self) -> None:
        assert self._requested.wait(2), "Provider did not receive the request"

    def release(self) -> None:
        self._released.set()


class WaveSpeedStudio:
    def __init__(self, credentials: SystemCredentials) -> None:
        self._credentials = credentials
        self._key = "test-key"
        credentials.save_key("wavespeed", self._key)
        self._traffic = WaveSpeedExchanges()
        self._now = 100.0
        self.service = WaveSpeedService(
            self._traffic,
            partial(SupplyKey, credentials, "wavespeed"),
            reads_usd=Decimal(0),
            now=lambda: self._now,
        )

    def incomplete_estimate(self) -> None:
        self._traffic.replay("o2-one-wav", reply={"code": 200, "data": {}})

    def discounted_estimate(self, amount: float) -> None:
        reply = capture("o2-one-wav")["reply"]
        # Only the payable total is scripted. The captured rate belongs to the list price.
        del reply["data"]["discount_rate"]
        reply["data"]["discounted_price"] = amount
        self._traffic.replay("o2-one-wav", reply=reply)

    def list_price_estimate(self) -> None:
        self._traffic.replay("o2-one-wav")

    def accept(self) -> None:
        self._traffic.replay("o2-created")

    @contextmanager
    def lose_submission_reply(self) -> Iterator[HeldReply]:
        reply = HeldReply()
        self._traffic.replay(
            "o2-created", reply=TimeoutError(), before_reply=reply.pause
        )
        try:
            yield reply
        finally:
            reply.release()

    def advance(self, seconds: float) -> None:
        self._now += seconds

    def rate_limit(self, seconds: int) -> None:
        self._traffic.replay("o2-processing", status=429, retry_after=str(seconds))

    def expired_link(self) -> None:
        self._traffic.expect("GET", self._report_completion(), b"", status=403)

    def deleted(self) -> None:
        completed = capture("o2-completed")["reply"]["data"]
        data = {"id": completed["id"], "model": completed["model"], "status": "deleted"}
        self._traffic.replay("o2-completed", reply={"code": 200, "data": data})

    def processing(self) -> None:
        self._traffic.replay("o2-processing", key=self._key)

    def replace_key(self) -> None:
        self._key = "replacement-key"
        self._credentials.save_key("wavespeed", self._key)

    def _report_completion(self) -> str:
        self._traffic.replay("o2-completed", key=self._key)
        return capture("o2-completed")["reply"]["data"]["outputs"][0]

    @contextmanager
    def interrupt_download(self) -> Iterator[HeldReply]:
        reply = HeldReply()
        url = self._report_completion()
        self._traffic.expect(
            "GET",
            url,
            b"RIFF",
            declared_length=512,
            before_reply=reply.pause,
        )
        try:
            yield reply
        finally:
            reply.release()

    def deliver_partial_frame(self, audio: bytes) -> None:
        # Reclassify the last sample byte as padding. HTTP and RIFF lengths still agree.
        assert audio[32:36] == b"\x02\0\x10\0"
        size = len(audio) - 44
        assert audio[36:44] == b"data" + size.to_bytes(4, "little")
        self.deliver(
            audio[:40] + (size - 1).to_bytes(4, "little") + audio[44:-1] + b"\0"
        )

    def deliver(self, audio: bytes) -> None:
        url = self._report_completion()
        self._traffic.expect("GET", url, audio)

    def complete(self) -> None:
        self._traffic.complete()

    def accept_second_song(self) -> None:
        song = capture("o2-created")["body"]
        song.update(lyrics="[Verse]\nThe hills sing.", prompt="Quiet piano")
        price = capture("o2-one-wav")["body"]
        price["input"] = song
        self._traffic.replay("o2-one-wav", body=price)
        created = capture("o2-created")["reply"]
        created["data"].update(input=song, id="1" * 32)
        self._traffic.replay("o2-created", body=song, reply=created)

    def deliver_second_song(self, audio: bytes) -> None:
        completed = capture("o2-completed")["reply"]
        data = completed["data"]
        api = data["urls"]["get"].replace(data["id"], "1" * 32)
        media = data["outputs"][0].replace(".wav", "-second.wav")
        data.update(id="1" * 32, outputs=[media], urls={"get": api})
        self._traffic.replay("o2-completed", url=api, reply=completed)
        self._traffic.expect("GET", media, audio)
