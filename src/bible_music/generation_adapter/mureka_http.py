"""Mureka exchanges. Composition must supply a single-exchange transport."""

import json
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Optional
from urllib.parse import urlsplit
from urllib.request import Request

from bible_music.app.generation.errors import RecoveryFailed
from bible_music.app.settings.commands import SupplyKeyCommand
from bible_music.app.settings.errors import CredentialUnavailable
from bible_music.app.settings.ports.inbound import SupplyKeyPort
from bible_music.domain.generation_request import GenerationRequest
from bible_music.domain.usd import USD

from .pcm import require_wav

_ORIGIN = "https://api.mureka.ai"
type Supply = Callable[[Callable[[str], None]], SupplyKeyPort]


@dataclass(frozen=True)
class MurekaService:
    exchange: Callable[[Request], tuple[int, bytes]]
    maximum: Callable[[GenerationRequest, int], Optional[USD]]
    confirmed_charge: Callable[[str], Optional[USD]]


@dataclass(frozen=True)
class Session:
    service: MurekaService
    key: str = field(repr=False)

    def request(
        self, path: str, body: Optional[dict[str, object]] = None
    ) -> dict[str, object]:
        headers = {"Authorization": f"Bearer {self.key}"}
        data = None
        if body is not None:
            headers["Content-Type"] = "application/json"
            data = json.dumps(body).encode()
        request = Request(_ORIGIN + path, data=data, headers=headers)
        try:
            status, raw = self.service.exchange(request)
            if status == 401:
                raise RecoveryFailed(
                    "Mureka authentication failed. Check the key in Settings."
                )
            if status == 429:
                raise RecoveryFailed("Mureka rate or quota limit reached. Try later.")
            if status == 200:
                reply = json.loads(raw)
                if isinstance(reply, dict):
                    return reply
        except (OSError, ValueError):
            pass
        raise RecoveryFailed("Mureka returned no usable reply.")


def open_session(service: MurekaService, supply: Supply) -> Session:
    keys: list[str] = []
    try:
        supply(keys.append)(SupplyKeyCommand())
    except CredentialUnavailable:
        pass
    if not keys:
        raise RecoveryFailed("Restore access to the Mureka key in Settings.")
    return Session(service, keys[0])


def download(service: MurekaService, url: object) -> bytes:
    # Construct an independent request. Even signed links never get the API header.
    if isinstance(url, str):
        try:
            target = urlsplit(url)
            if target.scheme == "https" and target.hostname and target.username is None:
                status, wav = service.exchange(Request(url))
                if status == 200 and wav:
                    require_wav(wav)
                    return wav
        except (OSError, ValueError):
            pass
    raise RecoveryFailed("Mureka original unavailable. Resume to try a fresh link.")
