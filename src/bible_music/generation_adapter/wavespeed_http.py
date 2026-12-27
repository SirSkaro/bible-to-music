"""WaveSpeed v3 API exchanges for the dedicated O2 route."""

import json
from collections.abc import Callable
from dataclasses import dataclass, field
from decimal import Decimal, InvalidOperation
from http.client import HTTPSConnection
from re import fullmatch
from time import time
from typing import Self

from bible_music.app.generation.errors import RecoveryFailed
from bible_music.app.settings.commands import SupplyKeyCommand
from bible_music.app.settings.errors import CredentialUnavailable
from bible_music.app.settings.ports.inbound import SupplyKeyPort
from bible_music.domain.generation_progress import GenerationReport

from .https import TemporaryFailure, exchange
from .pcm import require_wav

TEMPORARY = (429, 500, 502, 503, 504)
API = "https://api.wavespeed.ai/api/v3"
MODEL = "mureka-ai/mureka-o2/generate-song"


@dataclass(frozen=True)
class WaveSpeedService:
    connect: Callable[..., HTTPSConnection]
    supply: Callable[[Callable[[str], None]], SupplyKeyPort]
    reads_usd: Decimal | None
    now: Callable[[], float] = time

    def download(self, url: str) -> bytes:
        if not fullmatch(
            r"https://d2h7xmz5gqybh9[.]cloudfront[.]net/output/[A-Za-z0-9_-]+[.]wav",
            url,
        ):
            raise RecoveryFailed("No trusted WaveSpeed WAV link.")
        status, raw = exchange(
            self.connect, url, {}, None, 134_217_728, temporary=TEMPORARY
        )
        if status in (403, 404):
            raise TemporaryFailure("WaveSpeed media link expired or unavailable.")
        if status != 200:
            raise RecoveryFailed("WaveSpeed media unavailable.")
        require_wav(raw)
        return raw

    def session(self) -> "Session":
        keys: list[str] = []
        try:
            self.supply(keys.append)(SupplyKeyCommand())
        except CredentialUnavailable:
            keys.clear()
        match keys:
            case [key] if fullmatch(r"[!-~]+", key):
                return Session(self, key)
        raise RecoveryFailed("Restore access to the WaveSpeed key in Settings.")


@dataclass(frozen=True)
class Session:
    service: WaveSpeedService
    key: str = field(repr=False)

    def price(self, inputs: dict[str, object]) -> object:
        data = self._request("/model/price", {"model_id": MODEL, "input": inputs})
        return discounted_price(data)

    def submit(self, inputs: dict[str, object]) -> str:
        data = self._request("/" + MODEL, inputs)
        return accepted_prediction(data, inputs)

    def prediction(self, job: str) -> "Prediction":
        data = self._request(f"/predictions/{prediction_id(job)}/result")
        return Prediction.from_reply(job, data)

    def _request(
        self, path: str, body: dict[str, object] | None = None
    ) -> dict[str, object]:
        headers = {"Authorization": f"Bearer {self.key}"}
        payload = None
        if body is not None:
            headers["Content-Type"] = "application/json"
            payload = json.dumps(body).encode()
        status, raw = exchange(
            self.service.connect,
            API + path,
            headers,
            payload,
            1_048_576,
            temporary=TEMPORARY,
        )
        try:
            reply = json.loads(raw, parse_float=Decimal)
            match status, reply:
                case 200, {"code": 200, "data": dict() as data}:
                    return data
        except (InvalidOperation, ValueError, RecursionError):
            pass
        raise RecoveryFailed("No usable WaveSpeed reply.")


def discounted_price(data: dict[str, object]) -> object:
    if data.get("model_id") == MODEL and data.get("currency") == "USD":
        return data.get("discounted_price")
    return None


def accepted_prediction(data: dict[str, object], inputs: dict[str, object]) -> str:
    match data:
        case {
            "model": model,
            "code": code,
            "input": {"number_of_songs": count} as song,
            "status": "created" | "processing" | "completed",
        } if (
            model == MODEL
            and type(code) is int
            and code == 0
            and type(count) is int
            and song == inputs
        ):
            return prediction_id(data.get("id"))
    raise RecoveryFailed("WaveSpeed did not confirm the submitted request.")


def prediction_id(job: object) -> str:
    if isinstance(job, str) and fullmatch(
        r"[0-9a-f]{32}|[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}", job
    ):
        return job
    raise RecoveryFailed("No usable WaveSpeed prediction ID. Do not resubmit.")


@dataclass(frozen=True)
class Prediction:
    report: GenerationReport
    media: str | None = field(default=None, repr=False)

    @classmethod
    def from_reply(cls, job: str, data: dict[str, object]) -> Self:
        if data.get("id") != job or data.get("model") != MODEL:
            raise RecoveryFailed("WaveSpeed returned a different prediction.")
        code = data.get("code")
        match data:
            case {"status": "deleted"} if data.get("outputs", []) == []:
                return cls(
                    GenerationReport(
                        None, delivery_loss="WaveSpeed deleted the prediction."
                    )
                )
            case {"status": "failed" | "cancelled" | "timeout", "outputs": []}:
                return cls(GenerationReport(None, ()))
        if type(code) is int and code == 0:
            match data:
                case {"status": "created" | "processing", "outputs": []}:
                    return cls(GenerationReport(None))
                case {"status": "completed", "outputs": [str(url)]}:
                    return cls(GenerationReport(None, (job,)), url)
        raise RecoveryFailed("Inconclusive WaveSpeed prediction.")
